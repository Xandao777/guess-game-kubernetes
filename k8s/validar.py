import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent.parent
NAMESPACE = "guess-game"


def wait_for(check, description, timeout=180):
    print(description, flush=True)
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            value = check()
            if value:
                return value
        except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            last_error = error
        time.sleep(3)
    raise RuntimeError(f"Tempo esgotado: {description}. Ultimo erro: {last_error}")


def main():
    parser = argparse.ArgumentParser(description="Testa o jogo, recuperacao, persistencia e HPA no k3d.")
    parser.add_argument("--context", default="k3d-guess-game")
    parser.add_argument("--port", type=int, default=8081)
    args = parser.parse_args()
    results = {"context": args.context, "inicio": datetime.now(timezone.utc).isoformat(), "testes": []}
    evidence = ROOT / "validacao"
    evidence.mkdir(exist_ok=True)
    forward = None

    def kube(*command):
        result = subprocess.run(
            ["kubectl", "--context", args.context, "-n", NAMESPACE, *command],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        )
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return result.stdout

    def get(kind, *options):
        return json.loads(kube("get", kind, *options, "-o", "json"))

    def ready_backends():
        return [pod for pod in get("pods", "-l", "app=backend")["items"]
                if not pod["metadata"].get("deletionTimestamp") and
                any(c["type"] == "Ready" and c["status"] == "True"
                    for c in pod.get("status", {}).get("conditions", []))]

    def check_game():
        body, _ = http(f"/guess/{game_id}", {"guess": password})
        if json.loads(body).get("result") != "Correct":
            raise RuntimeError("O jogo armazenado nao foi recuperado")
        return True

    def http(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(f"http://127.0.0.1:{args.port}{path}", data=data,
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=10) as response:
            return response.read().decode(), response.headers

    def passed(name):
        results["testes"].append(name)
        print("OK: " + name, flush=True)

    try:
        if not args.context.startswith("k3d-"):
            raise RuntimeError("Este teste deve usar um contexto k3d dedicado ao exercicio")
        kube("get", "nodes")
        for resource in ["statefulset/postgres", "deployment/backend", "deployment/frontend"]:
            kube("rollout", "status", resource, "--timeout=180s")
        wait_for(lambda: len(ready_backends()) >= 2, "Aguardando pelo menos dois backends prontos")
        kube("delete", "job", "carga-backend", "--ignore-not-found", "--wait=true")

        with socket.socket() as probe:
            probe.bind(("127.0.0.1", args.port))
        forward = subprocess.Popen(
            ["kubectl", "--context", args.context, "-n", NAMESPACE,
             "port-forward", "service/frontend", f"{args.port}:80", "--address=127.0.0.1"],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        wait_for(lambda: http("/health")[0], "Aguardando acesso pelo frontend", timeout=60)
        for path in ["/", "/maker", "/breaker"]:
            if '<div id="root">' not in http(path)[0]:
                raise RuntimeError(f"Frontend nao encontrado em {path}")
        password = secrets.token_hex(6)
        game_id = json.loads(http("/create", {"password": password})[0])["game_id"]
        for _ in range(40):
            check_game()
        wrong = json.loads(http(f"/guess/{game_id}", {"guess": password + "x"})[0])
        if wrong.get("result") != "Incorrect. Guess is too long":
            raise RuntimeError("Resposta do jogo diferente da original")
        served = []
        for pod in ready_backends():
            name = pod["metadata"]["name"]
            if f"/guess/{game_id}" in kube("logs", name, "-c", "backend", "--since=5m"):
                served.append(name)
        if len(served) < 2:
            raise RuntimeError(f"Requisicoes nao comprovadas em dois Pods: {served}")
        results["pods_atendendo"] = served
        passed("frontend, jogo e distribuicao entre Pods pelo Service")

        old_pod = ready_backends()[0]
        kube("delete", "pod", old_pod["metadata"]["name"], "--wait=true", "--timeout=90s")
        wait_for(lambda: len(ready_backends()) >= 2, "Aguardando substituicao do Pod do backend")
        wait_for(check_game, "Conferindo jogo depois da substituicao")
        passed("recuperacao apos remover um Pod do backend")

        pvc_uid = get("pvc", "postgres-data")["metadata"]["uid"]
        old_db_uid = get("pod", "postgres-0")["metadata"]["uid"]
        kube("delete", "pod", "postgres-0", "--wait=true", "--timeout=90s")
        wait_for(lambda: get("pod", "postgres-0")["metadata"]["uid"] != old_db_uid,
                 "Aguardando novo Pod do PostgreSQL")
        kube("rollout", "status", "statefulset/postgres", "--timeout=180s")
        wait_for(check_game, "Conferindo persistencia e recuperacao das conexoes")
        if get("pvc", "postgres-data")["metadata"]["uid"] != pvc_uid:
            raise RuntimeError("O PVC foi substituido")
        passed("jogo preservado no mesmo PVC apos recriar o PostgreSQL")

        def metrics_ready():
            hpa = get("hpa", "backend")
            return hpa if any(c["type"] == "ScalingActive" and c["status"] == "True"
                              for c in hpa.get("status", {}).get("conditions", [])) else False

        hpa = wait_for(metrics_ready, "Aguardando metricas validas no HPA")
        minimum = hpa["spec"]["minReplicas"]
        wait_for(lambda: get("deployment", "backend")["spec"]["replicas"] == minimum and
                 len(ready_backends()) == minimum, "Aguardando numero minimo de replicas", timeout=360)
        results["replicas_iniciais"] = minimum
        try:
            kube("apply", "-f", "k8s/tests/carga.yaml")
            replicas = wait_for(lambda: len(ready_backends()) if len(ready_backends()) > minimum else False,
                                "Aguardando HPA aumentar replicas sob carga", timeout=240)
            results["replicas_sob_carga"] = replicas
            results["hpa_sob_carga"] = get("hpa", "backend")["status"]
            passed("HPA aumentou replicas com carga HTTP na aplicacao")
        finally:
            kube("delete", "job", "carga-backend", "--ignore-not-found", "--wait=true")
        wait_for(lambda: get("deployment", "backend")["spec"]["replicas"] == minimum and
                 len(ready_backends()) == minimum, "Aguardando HPA reduzir replicas sem carga", timeout=360)
        wait_for(check_game, "Conferindo jogo depois do autoscaling")
        passed("HPA retornou ao minimo sem perder o jogo")
        results["resultado"] = "OK"
        print("Validacao Kubernetes concluida.", flush=True)
    except Exception as error:
        results["resultado"] = "FALHOU"
        results["erro"] = str(error)
        raise
    finally:
        if forward:
            forward.terminate()
            try:
                forward.wait(timeout=10)
            except subprocess.TimeoutExpired:
                forward.kill()
                forward.wait()
        (evidence / "resultado.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

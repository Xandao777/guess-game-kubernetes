import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parent.parent


def tool(name, local):
    found = shutil.which(name)
    candidate = ROOT / local
    if found:
        return found
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError(f"Instale {name} e confira se esta no PATH")


def run(*command):
    subprocess.run(command, cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description="Instala o jogo usando imagens publicadas, sem fazer build.")
    parser.add_argument("--context", default="k3d-guess-game")
    parser.add_argument("--criar-cluster", action="store_true")
    parser.add_argument("--helm", action="store_true")
    args = parser.parse_args()
    kubectl = tool("kubectl", "tools/kubectl.exe")
    if not args.context.startswith("k3d-"):
        raise RuntimeError("Use o contexto k3d do exercicio")
    run(sys.executable, "scripts/check-images.py", *(["--helm"] if args.helm else []))
    if args.criar_cluster:
        if args.context != "k3d-guess-game":
            raise RuntimeError("A criacao usa o contexto k3d-guess-game definido em k8s/k3d.yaml")
        k3d = tool("k3d", "tools/k3d.exe")
        run("docker", "info", "--format", "{{.ServerVersion}}")
        clusters = json.loads(subprocess.check_output([k3d, "cluster", "list", "-o", "json"], text=True))
        if any(cluster["name"] == "guess-game" for cluster in clusters):
            run(k3d, "cluster", "start", "guess-game")
        else:
            run(k3d, "cluster", "create", "--config", "k8s/k3d.yaml")

    prefix = [kubectl, "--context", args.context]
    run(*prefix, "get", "nodes")
    run(*prefix, "get", "storageclass", "local-path")
    run(*prefix, "-n", "kube-system", "rollout", "status", "deployment/metrics-server", "--timeout=180s")
    if args.helm:
        helm = tool("helm", "tools/windows-amd64/helm.exe")
        run(helm, "upgrade", "--install", "guess-game", "k8s/chart", "--namespace", "guess-game",
            "--create-namespace", "--kube-context", args.context, "--wait", "--timeout", "5m")
    else:
        run(*prefix, "apply", "-k", "k8s")
    for resource in ["statefulset/postgres", "deployment/backend", "deployment/frontend"]:
        run(*prefix, "-n", "guess-game", "rollout", "status", resource, "--timeout=180s")
    run(*prefix, "-n", "guess-game", "get", "pods,svc,pvc,hpa")
    print(f"\nPara acessar: kubectl --context {args.context} -n guess-game port-forward service/frontend 8081:80")
    print("URL: http://localhost:8081")


if __name__ == "__main__":
    main()

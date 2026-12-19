import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess

import yaml


ROOT = Path(__file__).resolve().parent.parent


def run(*command):
    return subprocess.check_output(command, cwd=ROOT, text=True, encoding="utf-8")


def objects(content):
    return {(item["kind"], item["metadata"]["name"]): item
            for item in yaml.safe_load_all(content) if item}


def normalize(item):
    item = deepcopy(item)
    item["metadata"].pop("namespace", None)
    pod = item.get("spec", {}).get("template", {}).get("metadata", {})
    pod.pop("annotations", None)
    return item


def check(bundle):
    backend = bundle[("Deployment", "backend")]
    frontend = bundle[("Deployment", "frontend")]
    postgres = bundle[("StatefulSet", "postgres")]
    hpa = bundle[("HorizontalPodAutoscaler", "backend")]
    for deployment in [backend, frontend, postgres]:
        spec = deployment["spec"]
        assert spec["selector"]["matchLabels"].items() <= spec["template"]["metadata"]["labels"].items()
        name = deployment["metadata"]["name"]
        service = bundle[("Service", name)]
        assert service["spec"]["selector"].items() <= spec["template"]["metadata"]["labels"].items()
        containers = spec["template"]["spec"]["containers"]
        for container in containers:
            ports = {p["containerPort"] for p in container["ports"]}
            ports.update(p["name"] for p in container["ports"] if "name" in p)
            assert service["spec"]["ports"][0]["targetPort"] in ports
            assert container["resources"]["requests"]["cpu"]
            assert container["resources"]["requests"]["memory"]
            assert all(probe in container for probe in ["startupProbe", "readinessProbe", "livenessProbe"])
        for env in spec["template"]["spec"].get("containers", []) + spec["template"]["spec"].get("initContainers", []):
            for entry in env.get("envFrom", []):
                assert ("ConfigMap", entry["configMapRef"]["name"]) in bundle
            for entry in env.get("env", []):
                ref = entry["valueFrom"]["secretKeyRef"]
                secret = bundle[("Secret", ref["name"])]
                assert ref["key"] in secret.get("stringData", secret.get("data", {}))

    assert "replicas" not in backend["spec"], "O apply nao deve sobrescrever o numero controlado pelo HPA"
    assert hpa["apiVersion"] == "autoscaling/v2"
    assert hpa["spec"]["scaleTargetRef"]["name"] == "backend"
    assert hpa["spec"]["scaleTargetRef"]["kind"] == "Deployment"
    assert 2 <= hpa["spec"]["minReplicas"] <= hpa["spec"]["maxReplicas"]
    template = backend["spec"]["template"]["spec"]
    assert template["initContainers"][0]["image"] == template["containers"][0]["image"]
    claim = postgres["spec"]["template"]["spec"]["volumes"][0]["persistentVolumeClaim"]["claimName"]
    assert ("PersistentVolumeClaim", claim) in bundle
    assert bundle[("PersistentVolumeClaim", claim)]["spec"]["storageClassName"] == "local-path"
    for deployment in [backend, frontend]:
        for container in deployment["spec"]["template"]["spec"]["containers"]:
            assert container["image"].startswith("docker.io/alexjanuariio/")
            assert container["imagePullPolicy"] == "Always"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--helm", default=shutil.which("helm"))
    args = parser.parse_args()
    raw = objects(run("kubectl", "kustomize", "k8s"))
    check(raw)
    print(f"Kustomize: {len(raw)} objetos; referencias, probes, imagens, PVC e HPA conferidos.")
    if args.helm:
        run(args.helm, "lint", "k8s/chart")
        chart = objects(run(args.helm, "template", "guess-game", "k8s/chart", "--namespace", "guess-game"))
        check(chart)
        expected = {key: normalize(value) for key, value in raw.items() if key[0] != "Namespace"}
        actual = {key: normalize(value) for key, value in chart.items()}
        assert actual == expected, "Chart e manifestos possuem configuracoes diferentes"
        print(f"Helm: {len(chart)} objetos; configuracao equivalente aos manifestos.")
    else:
        print("Helm nao encontrado; validacao do chart nao executada.")


if __name__ == "__main__":
    main()

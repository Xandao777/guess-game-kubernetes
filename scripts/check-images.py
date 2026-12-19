import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def check_image(repository, tag):
    query = urlencode({"service": "registry.docker.io", "scope": f"repository:{repository}:pull"})
    with urlopen("https://auth.docker.io/token?" + query, timeout=20) as response:
        token = json.load(response)["token"]
    request = Request(
        f"https://registry-1.docker.io/v2/{repository}/manifests/{tag}",
        method="HEAD",
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            print(f"OK: docker.io/{repository}:{tag} ({response.headers.get('Docker-Content-Digest')})")
    except HTTPError as error:
        raise RuntimeError(f"Imagem publica indisponivel: {repository}:{tag} (HTTP {error.code}). Publique a imagem e confira a visibilidade no Docker Hub.") from error


def main():
    parser = argparse.ArgumentParser(description="Confere acesso publico as imagens configuradas, sem login.")
    parser.add_argument("--helm", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    if args.helm:
        local_helm = root / "tools/windows-amd64/helm.exe"
        helm = shutil.which("helm") or (str(local_helm) if local_helm.is_file() else "helm")
        command = [helm, "template", "guess-game", "k8s/chart", "--namespace", "guess-game"]
    else:
        command = ["kubectl", "kustomize", "k8s"]
    rendered = subprocess.check_output(command, cwd=root, text=True, encoding="utf-8")
    images = set(re.findall(r'^[ \t]*(?:-[ \t]+)?image:\s*[\"\']?([^\s\"\']+)', rendered, re.MULTILINE))
    application = sorted(image for image in images if "/guess-game-" in image)
    if len(application) != 2:
        raise RuntimeError(f"Esperadas duas imagens da aplicacao, encontradas: {application}")
    for image in application:
        image = image.removeprefix("docker.io/")
        repository, tag = image.rsplit(":", 1)
        check_image(repository, tag)


if __name__ == "__main__":
    main()

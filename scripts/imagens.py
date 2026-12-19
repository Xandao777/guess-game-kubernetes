import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description="Constroi as imagens do exercicio; --push publica no Docker Hub.")
    parser.add_argument("--usuario", default="alexjanuariio")
    parser.add_argument("--tag", default="k8s-1.0.0")
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    for name, context in [("backend", "."), ("frontend", "frontend")]:
        image = f"docker.io/{args.usuario}/guess-game-{name}:{args.tag}"
        subprocess.run(["docker", "build", "--pull", "-t", image, context], cwd=root, check=True)
        if args.push:
            subprocess.run(["docker", "push", image], cwd=root, check=True)
        print(image)


if __name__ == "__main__":
    main()

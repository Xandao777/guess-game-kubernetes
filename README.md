# Guess Game no Kubernetes

Trabalho prático da Unidade 2. O jogo usa React no frontend, Flask no backend
e PostgreSQL para guardar as partidas. A aplicação é uma adaptação para Kubernetes
do [Guess Game original](https://github.com/fams/guess_game). O código do jogo foi
preservado; a documentação original está em [README-original.md](README-original.md).

## Como rodar

Você precisa de Docker com contêineres Linux, k3d, kubectl e Python 3.10 ou mais
novo. Pode usar a VM do curso ou rodar na sua máquina. Se o Python na VM for
chamado de `python3`, use esse nome nos comandos abaixo.

Na raiz do repositório:

```bash
python scripts/instalar.py --criar-cluster
```

O script cria ou inicia o cluster `guess-game` e instala a aplicação. As imagens
já estão no Docker Hub: não precisa fazer build nem login.

- Backend: `alexjanuariio/guess-game-backend:k8s-1.0.0`
- Frontend: `alexjanuariio/guess-game-frontend:k8s-1.0.0`
- Banco: `postgres:16.10-bookworm`

Num segundo terminal, mantenha este comando aberto:

```bash
kubectl --context k3d-guess-game -n guess-game port-forward service/frontend 8081:80
```

Abra **http://localhost:8081**. Em **Create a Game**, crie uma palavra e copie
o **Game ID**. Em **Breaker**, use esse ID para tentar adivinhar. Se a porta
8081 estiver ocupada, troque `8081:80` por `8082:80` e acesse a porta 8082.

### Alternativa com Helm

Com Helm instalado, use o comando abaixo **no lugar** da instalação por
manifestos. Não instale pelos dois métodos no mesmo namespace.

```bash
python scripts/instalar.py --criar-cluster --helm
```

O Chart está em [k8s/chart](k8s/chart). O acesso por port-forward é o mesmo.

## O que foi instalado

| Componente | Para que serve |
| --- | --- |
| Namespace `guess-game` | Agrupa os recursos do jogo. |
| Frontend | Deployment com React servido pelo NGINX. O Service recebe o port-forward. |
| Backend | Deployment Flask. O Service `backend` distribui as conexões entre os Pods prontos. |
| PostgreSQL | StatefulSet com Service interno e PVC de 1 GiB. Os jogos continuam no mesmo volume quando o Pod é recriado. |
| ConfigMap e Secret | Guardam a configuração da aplicação e a senha de laboratório do banco. |
| HPA | Ajusta o backend de 2 a 5 réplicas. A meta é 70% do request de CPU, medido pelo Metrics Server. |

O NGINX encaminha as chamadas da API para o Service do backend. Não foi preciso
usar Ingress. Os manifestos, o Chart e o Job de carga estão em [k8s/](k8s/).

## Como testar

Feche o port-forward antes de rodar o teste, porque ele abre a porta 8081
sozinho. Rode apenas no cluster do exercício: o teste recria Pods e gera carga.

```bash
python k8s/validar.py
```

Na rodada de referência, o backend passou de **2 para 4 réplicas sob carga** e
voltou para **2** depois. Os detalhes estão em [VALIDACAO.md](VALIDACAO.md).

Para acompanhar o HPA em outro terminal:

```bash
kubectl --context k3d-guess-game -n guess-game get hpa backend -w
```

Se o HPA mostrar `<unknown>` logo após instalar, aguarde o Metrics Server
coletar as primeiras métricas. Se continuar assim, confira os eventos do HPA
com `kubectl --context k3d-guess-game -n guess-game describe hpa backend`.

Para parar o cluster sem apagar os dados, use `k3d cluster stop guess-game`.

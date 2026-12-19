# Jogo de adivinhação no Kubernetes

Trabalho prático da Unidade 2: executar o jogo com Flask, React, NGINX e PostgreSQL
no k3d, com persistência e escalabilidade automática do backend.

Aplicação original: https://github.com/fams/guess_game

Os fontes do jogo foram preservados. A referência é o commit
`2c159435e19104f7453e2e6001373ba891487de1` e a documentação original está em
`README-original.md`. Todos os objetos de implantação estão em `k8s/`.

## Pré-requisitos

- Docker funcionando com containers Linux.
- k3d e kubectl no PATH, ou a OVA do curso com essas ferramentas.
- Python 3.10 ou superior para os scripts de instalação e teste.
- Helm 3 ou superior, somente para a instalação pelo Chart.
- Internet para baixar as imagens públicas.

O arquivo `k8s/k3d.yaml` cria um servidor e um agente, usando K3s 1.35.5.
O cluster mantém o Metrics Server e o provisionador `local-path` do K3s.
Traefik e ServiceLB estão desabilitados porque o acesso será por port-forward.
Para esse cluster, use kubectl compatível com Kubernetes 1.35.

Se as ferramentas já estiverem na OVA, execute os comandos dentro dela.
Se na OVA o executável se chamar `python3`, use `python3` no lugar de `python`.
Não é necessário construir as imagens para instalar a aplicação.

## Imagens

| Componente | Imagem |
| --- | --- |
| Backend | `alexjanuariio/guess-game-backend:k8s-1.0.0` |
| Frontend | `alexjanuariio/guess-game-frontend:k8s-1.0.0` |
| Banco | `postgres:16.10-bookworm` |

Confira se as imagens da aplicação estão disponíveis sem autenticação:

```bash
python scripts/check-images.py
```

Esse comando consulta o Docker Hub e não faz build nem altera o cluster.
Se houver erro 401 ou 404, a imagem ainda não está pública com essa tag.

## Instalação com manifestos

Na raiz do repositório:

```bash
python scripts/instalar.py --criar-cluster
```

O script confere as imagens públicas, cria ou inicia o cluster `guess-game`, verifica
Metrics Server e armazenamento, aplica os manifestos e aguarda os serviços.
Ele não constrói imagens e não executa comandos Git.

Em um terminal separado, mantenha o acesso aberto:

```bash
kubectl --context k3d-guess-game -n guess-game port-forward service/frontend 8081:80
```

**URL: http://localhost:8081**

O frontend e a API são acessados pela mesma URL. Em **Create a Game**, crie uma
palavra e guarde o Game ID. Em **Breaker**, informe o Game ID e tente adivinhar.

Se a porta estiver ocupada, troque `8081:80` por outra porta local, como `8082:80`.
Não é necessário ingress-controller, NodePort ou Gateway API.

### Comandos equivalentes, sem o script

```bash
k3d cluster create --config k8s/k3d.yaml
kubectl --context k3d-guess-game -n kube-system rollout status deployment/metrics-server --timeout=180s
kubectl --context k3d-guess-game apply -k k8s
kubectl --context k3d-guess-game -n guess-game rollout status statefulset/postgres --timeout=180s
kubectl --context k3d-guess-game -n guess-game rollout status deployment/backend --timeout=180s
kubectl --context k3d-guess-game -n guess-game rollout status deployment/frontend --timeout=180s
```

Se o cluster já existir, use `k3d cluster start guess-game` no lugar da criação.
Use `apply -k k8s`, pois essa pasta também contém configuração do k3d, testes e o Chart.

### Cluster já existente na OVA

Veja os contextos disponíveis:

```bash
kubectl config get-contexts
```

Para usar um cluster k3d existente, passe seu contexto ao script:

```bash
python scripts/instalar.py --context k3d-NOME-DO-CLUSTER
```

Esse cluster precisa ter Metrics Server e a StorageClass `local-path` funcionando.
Use o mesmo contexto nos comandos de acesso e teste.

## Instalação alternativa com Helm

O Chart está em `k8s/chart`. Escolha Helm ou os manifestos para o namespace
`guess-game`; não aplique os dois métodos sobre os mesmos recursos.

Em um namespace ainda sem esta aplicação:

```bash
python scripts/instalar.py --criar-cluster --helm
```

Ou, com o cluster criado:

```bash
helm lint k8s/chart
helm upgrade --install guess-game k8s/chart --namespace guess-game --create-namespace --kube-context k3d-guess-game --wait --timeout 5m
```

O acesso continua sendo pelo port-forward do Service `frontend`.
As imagens, a senha, o armazenamento e os limites do HPA podem ser ajustados em
`k8s/chart/values.yaml` ou por um arquivo de valores passado com `-f`.

## Componentes e decisões

| Recurso | Função |
| --- | --- |
| Namespace `guess-game` | Agrupa os objetos da aplicação. |
| Deployment `frontend` | Executa NGINX com o React compilado. |
| Service `frontend` | Disponibiliza a porta 80 para o acesso por port-forward. |
| Deployment `backend` | Executa o Flask e permite criar múltiplas réplicas. |
| Service `backend` | Fornece endereço estável e distribui as conexões entre Pods prontos. |
| StatefulSet `postgres` | Mantém uma instância do banco. |
| Service `postgres` | Fornece o nome DNS interno do banco. |
| PVC `postgres-data` | Solicita 1 GiB de armazenamento `local-path`. |
| ConfigMap `jogo-config` | Fornece endereço, usuário, nome do banco e opções de execução. |
| Secret `jogo-secret` | Fornece a senha do banco. |
| HPA `backend` | Ajusta o número de réplicas de acordo com o consumo de CPU. |

O NGINX encaminha `/create`, `/guess/...` e `/health` para `backend:5000`.
As outras rotas são servidas pelo React, com fallback para `index.html`.
O balanceamento dos Pods é feito pelo Service, não por uma lista fixa de servidores
no NGINX. Cada chamada ao backend usa uma nova conexão ao Service.

O build do frontend usa Node 18.20.8 e a imagem final usa NGINX 1.28.0.
O backend usa Python 3.12. A aplicação continua com o servidor Flask sem debug,
com uma thread por processo, conforme o escopo do exercício.

O init container `preparar-banco` aguarda o PostgreSQL e usa a classe original
`PostgresRepository` para preparar a tabela. Um advisory lock serializa essa etapa,
evitando a criação concorrente da tabela quando vários Pods iniciam juntos.

O script de inicialização monitora a conexão com o banco. Se ela cair, encerra o
Flask e permite o reinício pelo Kubernetes. Startup, readiness e liveness probes
acompanham a inicialização e a saúde dos containers. A rota `/health` original não
consulta o banco; o teste funcional verifica também a criação e a consulta de jogos.

### Persistência

Os dados ficam no PVC, montado em `/var/lib/postgresql/data`, com PGDATA em um
subdiretório. Remover o Pod `postgres-0` não remove o PVC.

O armazenamento é local a um nó do k3d. Ele atende à persistência entre recriações
de Pods, mas não fornece replicação do banco nem sobrevivência à exclusão do cluster.
Excluir o namespace ou o PVC pode apagar os dados. No Helm, o PVC possui a política
`keep`, para não ser removido automaticamente no uninstall.

A senha `guess_local` é um valor de laboratório. Para alterá-la, configure o Secret
antes da primeira instalação. Trocar o Secret depois não altera a senha já gravada
no PostgreSQL: essa alteração exige também ajustar o usuário no banco.

## HPA

O HPA usa `autoscaling/v2`, aponta para o Deployment `backend` e mantém entre
duas e cinco réplicas. A meta é 70% do request de CPU de cada réplica.
O request de CPU é `50m`, portanto a meta equivale aproximadamente a `35m`
por réplica. O limit de CPU é `500m`; ele não é a base desse percentual.

O Deployment não fixa `spec.replicas`, para o apply não sobrescrever o número
controlado pelo HPA. O mínimo de duas réplicas é definido no HPA.
O Metrics Server fornece as métricas de recursos necessárias ao controlador.

Para acompanhar:

```bash
kubectl --context k3d-guess-game -n guess-game get hpa backend -w
kubectl --context k3d-guess-game -n guess-game top pods
```

Em outro terminal, aplique a carga HTTP:

```bash
kubectl --context k3d-guess-game apply -f k8s/tests/carga.yaml
```

O Job executa 32 clientes por até cinco minutos, fazendo chamadas reais a `/health`.
Observe o aumento de réplicas. Para encerrar a carga:

```bash
kubectl --context k3d-guess-game -n guess-game delete job carga-backend
```

A redução não é imediata: há uma janela de estabilização de 120 segundos e a
política remove no máximo uma réplica a cada 30 segundos.
Se aparecer `<unknown>` no HPA, confira o Metrics Server, os requests e os eventos:

```bash
kubectl --context k3d-guess-game -n guess-game describe hpa backend
kubectl --context k3d-guess-game -n kube-system logs deployment/metrics-server --tail=100
```

## Testar a instalação

Encerre seu port-forward antes de executar, pois o teste abre a porta 8081 por conta própria:

```bash
python k8s/validar.py
```

O script verifica frontend, jogo, atendimento em dois Pods, substituição de um Pod,
persistência após recriar o banco, aumento de réplicas sob carga e retorno ao mínimo.
Ele interrompe componentes deste ambiente de exercício e preserva o PVC.
Ao terminar, encerra o port-forward que abriu e salva `validacao/resultado.json`.

Se usar outro contexto ou outra porta:

```bash
python k8s/validar.py --context k3d-NOME-DO-CLUSTER --port 8082
```

Para conferir os fontes originais e a configuração sem executar a aplicação:

```bash
python scripts/check-upstream.py
python scripts/test-init-db.py
kubectl kustomize k8s
helm lint k8s/chart
```

Uma verificação adicional compara Chart e manifestos e confere suas referências:

```bash
python -m pip install -r requirements-validation.txt
python scripts/check-manifests.py
```

A [validação de referência](validacao/resultado-referencia.json) registra a rodada
no k3d: o backend passou de 2 para 4 réplicas e depois voltou ao mínimo.
Veja os demais resultados em [VALIDACAO.md](VALIDACAO.md).

## Atualizar

As imagens possuem tags explícitas. Para usar outra versão com manifestos, acrescente
o bloco `images` em `k8s/kustomization.yaml`, indicando `name`, `newName` e `newTag`
para cada imagem alterada, e reaplique:

```bash
kubectl --context k3d-guess-game apply -k k8s
kubectl --context k3d-guess-game -n guess-game rollout status deployment/backend
kubectl --context k3d-guess-game -n guess-game rollout status deployment/frontend
```

Ao substituir a imagem do backend no Kustomize, a referência do init container
também é atualizada. Com Helm, altere `images.backend` ou `images.frontend` nos
valores e execute novamente `helm upgrade --install` com os mesmos valores.

Antes de atualizar o banco, faça backup. Atualizações entre versões principais do
PostgreSQL precisam de migração; não basta trocar a tag mantendo o diretório antigo.

## Construir e publicar imagens — manutenção

Esta etapa é para o responsável pelo repositório, não para quem avalia a entrega.
As duas imagens da aplicação precisam estar públicas no Docker Hub antes da entrega.

```bash
docker login --username alexjanuariio
python scripts/imagens.py --push
python scripts/check-images.py
```

O script usa a tag `k8s-1.0.0`. Para uma nova versão, passe `--tag k8s-1.0.1`
e atualize os manifestos e os valores do Chart. Sem `--push`, ele apenas constrói.

## Encerrar

Para parar o acesso pelo port-forward, pressione Ctrl+C no terminal correspondente.
Para parar o cluster preservando seus containers e volumes:

```bash
k3d cluster stop guess-game
```

Não exclua o cluster, o namespace ou o PVC se quiser manter os jogos.

## Referências

- https://github.com/fams/guess_game
- https://k3d.io/stable/usage/configfile/
- https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale-walkthrough/
- https://helm.sh/docs/chart_template_guide/

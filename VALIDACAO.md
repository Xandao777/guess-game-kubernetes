# Validação do Guess Game

## Resultado no k3d

A [rodada de referência](validacao/resultado-referencia.json) foi executada no
contexto `k3d-guess-game`. Os cinco testes passaram:

| Teste | Resultado |
| --- | --- |
| Frontend e jogo | O frontend respondeu e dois Pods do backend atenderam requisições pelo Service. |
| Falha no backend | O Kubernetes substituiu um Pod removido, e o jogo continuou funcionando. |
| Persistência | O PostgreSQL foi recriado e o jogo permaneceu no mesmo PVC. |
| Aumento de réplicas | O HPA passou de 2 para 4 Pods sob carga HTTP. |
| Redução de réplicas | O HPA voltou ao mínimo de 2 Pods, sem perder o jogo. |

Também foram conferidos os manifestos, o Helm Chart e a inicialização do banco.
Para repetir o teste, siga o [README](README.md). O script gera um novo
`validacao/resultado.json` sem sobrescrever a evidência de referência.
Não é necessário fazer build nem login no Docker Hub para instalar o jogo.

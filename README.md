# Implementação v2 — reformulação espelhando Ghribi & Zeghlache (IEEE CLOUD, 2014)

Essa é a segunda versão do PLI, reformulada pra ficar parecida com o
modelo do artigo novo (Ghribi & Zeghlache, 2014) em vez de só generalizar
De (2022). Principais mudanças em relação à v1:

- **Tempo contínuo**, não discretizado em ciclos: cada processo tem um
  intervalo `[start, end]`, e dois processos conflitam se os intervalos se
  sobrepõem — exatamente como o artigo faz (lá, aresta = sobreposição de
  tempo entre RRUs).
- **Demanda por unidades, não "1 processo = 1 recurso"**: cada processo
  pede `demand` unidades de recurso (isso é a "capacidade múltipla" via o
  lado da demanda).
- **Agrupamento por cluster (a peça que faltava na v1)**: todas as
  unidades de um mesmo processo têm que cair no mesmo
  recurso/cluster/servidor. É essa restrição que torna o problema
  genuinamente difícil (sem ela, o problema degenera numa coloração de
  grafo de intervalo, que é polinomial — foi exatamente isso que a v1
  resolveu fácil demais em todas as escalas testadas).

## Estrutura

```
src/
  instance.py           # Process (start, end, demand, release) / Resource (color_weights) / Instance
  model_pli.py           # PLI de atribuição: x[u,c], z[c], s[i,j] -- objetivos "colors" e "cost"
  eegp_heuristic.py       # heurística adaptada do EEGP do artigo (Find-Color-Cluster + coloração gulosa)
  bruteforce.py            # validação exata em instâncias pequenas (enumera atribuição de cluster por processo)
  generate_instances.py   # gera as instâncias dos experimentos
  validate_bruteforce.py  # roda a validação PLI vs força bruta
  run_experiments.py      # roda tudo e salva results/resultados.csv
instances/    # instâncias geradas (JSON)
results/      # resultados.csv consolidado
```

## Formato de instância (JSON)

```json
{
  "name": "small_0",
  "processes": [
    {"id": "p0", "start": 1.2, "end": 4.5, "demand": 2, "release": 0.0}
  ],
  "resources": [
    {"id": "r0", "color_weights": [2.4, 1.1, 3.0]}
  ]
}
```

`n_colors` não é mais um campo salvo — é derivado (`len(color_weights)`). Cada
vaga individual tem seu próprio custo agora, em vez de um custo único por
recurso inteiro.

`release` só é usado numa eventual variante dinâmica (ainda não
implementada nesta v2 — ver "Próximos passos").

## Modelo PLI

Cada processo `i` com demanda `r_i` vira `r_i` "unidades" (RRUs). Cada
recurso `j` com capacidade `n_colors_j` oferece `n_colors_j` "cores"
(VRUs).

Variáveis: `x[u,c]` (unidade `u` usa a cor `c`), `z[c]` (cor `c` em uso),
`s[i,j]` (processo `i` alocado ao recurso `j`), `y[j]` (recurso `j` ativo).

```
(1) sum_c x[u,c] = 1                para toda unidade u
(2) x[u,c] + x[v,c] <= 1             para unidades u,v de processos com intervalo sobreposto, todo c
(3) x[u,c] <= z[c]                   para toda u,c
(4) sum_j s[i,j] = 1                 para todo processo i
(5) x[u,c] <= s[i,j]                 para u do processo i, c do recurso j
(6) y[j] >= s[i,j]                   para todo i,j
```

Objetivos (mantidos separados, não combinados como no artigo, pra deixar
o trade-off explícito):

- **A** — `min sum_c z[c]`: minimizar nº total de unidades de recurso usadas.
- **B** — `min sum_c weight_c * z[c]`: **weighted/minimum sum coloring** —
  minimizar a soma dos pesos das CORES efetivamente usadas (cada uma
  contando uma vez). Essa é uma generalização conhecida da coloração
  clássica, com resultados de complexidade próprios na literatura (Guan &
  Zhu, 1997, mostram NP-dificuldade mesmo em árvores). Antes o custo era
  por recurso inteiro (`weight_j * y[j]`); mover pra por-cor reconecta o
  objetivo B com essa família de problemas de coloração, em vez de ser só
  uma conta de bin-packing disfarçada.

## A segunda abordagem: EEGP adaptado

Em vez de uma segunda formulação de PLI, implementei a heurística do
próprio artigo (Algorithm 1, Find-Color-Cluster), adaptada pra decidir
por processo inteiro (não por unidade individual, já que agora todas as
unidades de um processo têm que ir pro mesmo cluster):

1. Pra cada recurso com vagas livres suficientes, calcula o custo
   **marginal** de usá-lo: reaproveita vagas já ativas primeiro (custo
   marginal zero — a cor já está "paga"), e só soma o custo das vagas
   novas que precisar abrir.
2. Escolhe o recurso de menor custo marginal entre os que servem.
3. Aloca as `demand` unidades do processo nesse recurso.

## Como rodar

```bash
cd src
python3 generate_instances.py     # gera todas as instâncias em ../instances
python3 validate_bruteforce.py    # confere PLI vs força bruta nas tiny_*
python3 run_experiments.py --time-limit 900
```

## Limitação de licença (continua valendo)

A licença Gurobi local é size-limited (~2000 variáveis/restrições). Nesse
modelo novo, o número de variáveis `x[u,c]` cresce com (unidades × cores),
e as restrições de conflito (2) crescem com (pares de unidades sobrepostas
× cores) — então o teto prático de instância aqui é bem menor que na v1
(em torno de 20 unidades / 10 cores). Com a licença acadêmica, dá pra
testar instâncias bem maiores.

## Resultado já observado

Com o objetivo B agora sendo weighted coloring (custo por cor, não por
recurso), a diferença entre PLI exato e EEGP ficou mais forte e mais
consistente: no custo, o EEGP erra entre 25-26% em 3 das 7 instâncias
(`large_1`, `medium_0`, `medium_1`), e **falha completamente** (não acha
nenhuma solução viável) em `small_0`, onde o PLI acha o ótimo sem
problema — uma decisão gulosa ruim no começo deixou a heurística sem
saída mais tarde, algo que uma busca exata nunca sofre. No nº de
unidades usadas (objetivo A), a diferença continua pequena (no máximo 1
unidade a mais).

## Próximos passos

- **Alocação dinâmica**: a v1 tinha uma simulação de chegada incremental
  (rolling horizon) que precisa ser readaptada pra esse modelo de tempo
  contínuo — congelar processos já "em andamento" e re-resolver o PLI pros
  que ainda não começaram.
- **Instâncias maiores com a licença acadêmica**, pra ver se o PLI exato
  de fato bate no limite de 15-30min nalgum ponto (aqui ele continua
  resolvendo quase instantâneo, só que agora por restrição de licença, não
  porque o problema seja estruturalmente fácil).
- **Comparar diretamente com os números do artigo** (Tabela II e Figuras
  5-10 de Ghribi & Zeghlache): eles reportam gap EEGP-vs-exato de
  0,001-0,0014% e convergência do exato de até 31min em grafos de ~400
  nós — dá pra tentar reproduzir esses números de referência.

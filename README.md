# NR Assistente: CIPA, SESMT e EPI com RAG e cálculo determinístico

Assistente para dúvidas sobre a **NR-04 (SESMT)**, a **NR-05 (CIPA)** e a **NR-06 (EPI)**:

- responde sobre o texto das normas **citando NR, item e página**;
- **dimensiona CIPA e SESMT** a partir do CNAE e do número de empregados, com os números saindo de código testado, não do LLM.

> Não substitui a análise de um profissional de SST. As interpretações adotadas estão listadas abaixo.

## O problema

Dimensionar CIPA e SESMT parece simples, mas exige cruzar três tabelas: CNAE → grau de risco (NR-04, Anexo I, 673 classes) → Quadro I da NR-05 ou Anexo II da NR-04. Há também regras que confundem: "grupo de 4.000 ou fração acima de 2.000", profissionais em tempo parcial (`1*`), substituição do auxiliar de enfermagem (`1***`), o maior grau entre atividade principal e preponderante, a exigência de enfermeiro em hospitais.

LLMs erram esse tipo de consulta tabular com confiança e inventam números de item. Por isso, aqui o LLM **não faz conta**: ele entende a pergunta, chama a ferramenta certa e explica o resultado.

## Arquitetura

```mermaid
flowchart LR
    U[Pergunta] --> R{Roteador<br/>LangGraph}
    R -->|norma| B[buscar_trechos_nr] --> Q[(Qdrant)]
    B --> N[LLM responde<br/>só com os trechos + citação]
    R -->|cálculo| C[LLM com tool calling]
    C <-->|MCP stdio| T[consultar_grau_risco<br/>dimensionar_cipa<br/>dimensionar_sesmt]
    R -->|fora de escopo| F[Recusa padrão]
```

| Peça | Tecnologia |
|---|---|
| Orquestração | LangGraph (roteador + laço de ferramentas) |
| Ferramentas | Servidor **MCP** (FastMCP, stdio), consumido via `langchain-mcp-adapters` |
| LLM e embeddings | Gemini pelo endpoint compatível com OpenAI (troca de provedor = trocar `LLM_BASE_URL`) |
| Vetores | Qdrant (Docker), via API REST |
| Leitura dos PDFs | PyMuPDF |
| Avaliação | Golden set + LLM-as-judge + checagens determinísticas + baseline |
| Observabilidade | Langfuse (opcional, por variável de ambiente) |
| Interface | Página de chat em HTML/JS puro servida por Starlette (`nr_assistente/web.py`) e CLI |

A página mostra, ao lado de cada resposta, **como ela foi obtida**: a rota escolhida pelo roteador, cada ferramenta chamada no servidor MCP (argumentos e resultado, com fonte e observações) e os trechos da norma recuperados, marcando os que foram citados. Starlette e uvicorn já vêm como dependências do SDK do MCP, então a interface não acrescenta pacotes.

## Decisões de projeto

**1. Os números vêm de código, não do LLM.** `quadros.py` tem os dois quadros e as regras de borda; o LLM só escolhe a ferramenta e explica. A avaliação compara isso com o mesmo LLM respondendo sozinho.

**2. Dados só dos PDFs oficiais (gov.br) e na versão vigente.** O primeiro PDF da NR-04 que baixei era o texto de 2016. A NR-04 foi reescrita pela Portaria MTP nº 2.318/2022, que mudou o quadro de dimensionamento (ex.: "Aux./Téc. de Enfermagem" e a nota `***`). Troquei pelo PDF que a página oficial da norma aponta (`nr-04-atualizada-2023.pdf`) e conferi que NR-05 e NR-06 também são os linkados hoje.

**3. Tabelas lidas pelas bordas desenhadas, e conferidas.** O texto extraído do PDF embaralha as colunas, porque as células vazias somem. `pdf_tabelas.py` usa as linhas da tabela para montar a grade. Como isso foi conferido:
- `tests/test_quadros_pdf.py` compara **célula a célula** a transcrição dos quadros com a grade lida do PDF;
- a tabela CNAE → grau foi extraída por dois métodos independentes (bordas e texto com layout), que concordam nas **673 classes**;
- duas pegadinhas do PDF ficaram cobertas por teste: um grau "colado" ao texto (`artigos3`, CNAE 32.50-7) e uma linha de grupo (87.3) com grau impresso.

**4. Trechos por item normativo.** Cada trecho é um item (ex.: `5.4.13`, com suas alíneas e quebras de página), com seção e página. A citação sai pronta: `NR-05, item 5.4.13 (p. 4)`. Os quadros ficam fora do índice vetorial: quem responde por eles são as ferramentas.

**5. Atalho exato + busca semântica.** Se a pergunta cita um item ("o que diz o 4.5.1.2?"), ele é buscado por filtro e entra primeiro. O resto vem por similaridade, filtrando pela NR quando a pergunta a menciona.

**6. Ferramentas via MCP.** O mesmo servidor serve o agente deste projeto e qualquer cliente MCP (Claude Desktop, Cursor etc.). O agente mantém **uma sessão MCP por execução**, sem subir um processo por chamada.

**7. Qdrant pela API REST.** O `qdrant-client` depende de gRPC, e a política de controle de aplicativos do Windows onde desenvolvi bloqueia a DLL do gRPC. Em vez de contornar a política, escrevi um cliente REST mínimo (`vectorstore.py`) com o que o projeto usa.

**8. Problemas de integração que só apareceram rodando de verdade:**
- **Chamadas sem timeout.** Um modelo travava com `response_format: json_schema`, e sem timeout cada chamada podia esperar até 10 minutos. Agora há timeout de 90 s, e o roteador e o juiz usam saída estruturada por tool calling.
- **Thought signatures do Gemini 3.** Os modelos exigem que a "assinatura de raciocínio" de cada chamada de ferramenta volte no turno seguinte. O caminho compatível com OpenAI do LangChain a descarta (erro 400), então o projeto usa a integração nativa (`langchain-google-genai`).
- **numpy dentro do servidor MCP.** O SDK da OpenAI decodifica embeddings em base64 com numpy, e o carregamento dessa DLL travava dentro do servidor MCP. Pedir `encoding_format="float"` elimina a dependência. Achei isso com `faulthandler`, despejando a pilha do servidor enquanto ele estava travado.
- **Cota gratuita.** No plano gratuito, cada texto de um lote de embeddings conta como uma requisição (100/min), e há modelos com 20 requisições por dia. A ingestão controla o ritmo, e a avaliação grava cada pergunta e continua de onde parou se a cota acabar.

**9. Interpretações explícitas, não escondidas no prompt:**
- CIPA acima de 10.000: só **grupos completos** de 2.500, porque o Quadro I não fala em "fração", ao contrário da NR-04. A resposta avisa;
- SESMT acima de 5.000: faixa 3.501 a 5.000 + grupos de 4.000, contando como grupo o resto **maior que** 2.000 (nota `**`);
- tempo parcial: 15 h semanais (item 4.3.7), mesmo com a nota do quadro dizendo "mínimo de três horas".

## Avaliação

- `eval/golden.yaml`: 27 perguntas (12 de cálculo, 12 de norma, 3 fora de escopo). Os gabaritos de cálculo foram feitos à mão a partir dos quadros, e `tests/test_golden.py` garante que gabarito e ferramentas concordam.
- `python -m eval.avaliar`: roda o **agente** e um **baseline** (mesmo modelo, sem RAG nem ferramentas, instruído a citar o item da NR). Um **juiz LLM** compara as respostas com o gabarito e os pontos obrigatórios. Checagens determinísticas medem roteamento, uso de ferramenta e se o **item correto** foi citado.
- `python -m eval.avaliar_busca`: só a recuperação (hit@1/3/5 do item esperado), sem LLM.

### Resultados

Rodada de 03/12/2026, com `gemini-3.5-flash-lite` (agente, baseline e juiz) e `gemini-embedding-001`. Detalhes em `eval/resultados/2026-12-03_1600.md` e `.json`.

| | Agente (RAG + ferramentas) | Baseline (mesmo LLM, sozinho) |
|---|---|---|
| Cálculo (CIPA, SESMT, grau de risco) | **12/12** | 1/12 |
| Perguntas sobre o texto da norma | **11/12** | 6/12 |
| Cita o item correto da norma | **12/12** | 0/12 |
| Fora de escopo (recusa) | 3/3 | n/a |

- Roteamento correto: 27/27. As 12 perguntas de cálculo passaram pelas ferramentas, e conferi que todas foram chamadas com o grau de risco e o número de empregados do gabarito.
- Recuperação (`eval.avaliar_busca`): o item esperado vem em 1º em 11/12 perguntas e entre os 3 primeiros em 12/12.
- Latência média: 21 s no agente contra 9 s no baseline, com limite de 8 requisições/min da cota gratuita.

O que os erros mostram:
- O baseline erra **números** com confiança: grau de risco do CNAE 62.01-5 (disse 1, é 2), suplentes da CIPA, composição do SESMT. Também cita a numeração **antiga** da NR-04 ("Quadro II", da versão anterior à Portaria 2.318/2022), e nenhum item citado por ele bate com o texto vigente (ex.: "5.7.4" para o mandato da CIPA, que hoje é o 5.4.6).
- O único erro do agente (n10) é de **recuperação**: a pergunta sobre CIPA na construção trouxe o item 3.1 do Anexo I, mas não o 3.1.1 (representante quando o canteiro não se enquadra no Quadro I). Uma busca híbrida ou trazer os subitens do item recuperado resolveria; fica como próximo passo.

Cuidados com estes números:
- 27 perguntas, escritas por mim, e o juiz é o mesmo modelo avaliado: os outros modelos disponíveis estavam sem cota gratuita (20 req/dia) ou sobrecarregados (503) no dia. Por isso li os 18 vereditos negativos e uma amostra dos positivos; as métricas de citação, roteamento e argumentos das ferramentas são determinísticas e não dependem do juiz.
- O baseline foi instruído a citar o item da NR, mas não recebeu o texto da norma. A comparação mede o ganho de dar ao modelo o texto e as ferramentas, não "o modelo é ruim".

## Testes

```bash
pytest            # 96 testes, sem chave de API nem rede
```

Cobrem: quadros (casos feitos à mão, fronteiras de faixa, grupos acima de 5.000 e 10.000), conferência com o PDF, CNAE (formatos, 673 classes, casos difíceis), chunking, servidor MCP, o grafo LangGraph (com LLM falso e roteiro fixo), a API web (com o mesmo LLM falso) e o gabarito.

## Como rodar

```bash
python -m venv .venv && .venv/Scripts/activate      # Windows (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env                                 # preencha GEMINI_API_KEY
docker compose up -d                                 # Qdrant
python -m nr_assistente.ingest                       # indexa NR-04, 05 e 06
python -m nr_assistente.web                          # interface em http://127.0.0.1:8010 (porta: WEB_PORT)
python -m nr_assistente.cli "Hospital com 800 trabalhadores, CNAE 86.10-1: como fica o SESMT?"
python -m eval.avaliar_busca
python -m eval.avaliar
```

`data/processed/cnae_grau_risco.csv` é gerado por `python -m scripts.extrair_cnae`.

Para usar as ferramentas em outro cliente MCP, aponte-o para `python -m nr_assistente.mcp_server` (stdio), com a raiz do projeto como diretório de trabalho.

## Limitações

- Cobre só NR-04, NR-05 e NR-06; outras NRs são recusadas.
- Cada pergunta é respondida de forma independente, sem memória da conversa. A interface web é para uso local: atende um pedido por vez (a cota gratuita é de poucas requisições por minuto) e não tem autenticação.
- O cálculo considera um estabelecimento e um grau de risco. Modalidades regionalizada, estadual e compartilhada, a regra de ME/EPP (4.5.3.1), terceiros (4.5.2) e canteiros de obra (4.5.4) são explicadas pelo texto, mas não entram na conta.
- O juiz é um LLM (nesta rodada, o mesmo modelo avaliado) e pode errar; por isso há checagens determinísticas ao lado. O golden set é pequeno (27 perguntas).
- Os PDFs dizem "Este texto não substitui o publicado no DOU", e isso vale aqui também.

## Fontes

PDFs oficiais em `data/raw/`, baixados das páginas das normas em gov.br (Ministério do Trabalho e Emprego):
- NR-04: `nr-04-atualizada-2023.pdf` (redação da Portaria MTP nº 2.318/2022, alterada pela 4.219/2022)
- NR-05: `NR05atualizada2023.pdf`
- NR-06: `nr-06-atualizada-2025-ii.pdf`

## Licença

[GNU AGPL-3.0](LICENSE). Você pode usar, estudar e modificar o código. Se oferecer uma versão modificada como serviço, precisa disponibilizar o código-fonte dela sob a mesma licença.

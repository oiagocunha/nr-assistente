Perguntei a um LLM quantos integrantes a CIPA de uma empresa de software com 120 empregados precisa.

Resposta: grau de risco 1, com 4 efetivos e 3 suplentes.
O correto: grau de risco 2, com 2 efetivos e 1 suplente.

Sou técnico em Segurança do Trabalho de formação e hoje trabalho com backend e IA, e o erro não me surpreendeu. Dimensionar CIPA e SESMT é cruzar três tabelas (CNAE → grau de risco → quadro da NR), com regras como "grupo de 4.000 ou fração acima de 2.000". É o tipo de consulta que um LLM erra com confiança.

Então construí um assistente para a NR-04, a NR-05 e a NR-06 com uma regra: o LLM não faz conta.

→ Cálculo: o LLM chama ferramentas de um servidor MCP, com os quadros oficiais em código testado.
→ Texto da norma: RAG em que cada trecho é um item da NR, e a resposta cita NR, item e página.
→ Fora do escopo: o assistente recusa, em vez de responder de memória.

Na interface, cada resposta vem acompanhada do caminho até ela: a rota escolhida, as ferramentas chamadas (com argumentos e resultado) e os trechos da norma citados.

Resultado em 27 perguntas, com o mesmo modelo dos dois lados:
• Cálculo: 12/12 com as ferramentas, contra 1/12 do LLM sozinho
• Texto da norma: 11/12 contra 6/12
• Citou o item correto da NR: 12/12 contra 0/12

O que mais me ensinou:
– O primeiro PDF da NR-04 que baixei era de 2016. A norma foi reescrita em 2022, e o quadro do SESMT mudou. O LLM sozinho também citava a numeração antiga.
– Li as tabelas do PDF pelas bordas desenhadas e escrevi um teste que confere a transcrição célula a célula.
– A busca travava dentro do servidor MCP. Despejei a pilha do processo e achei a causa: o numpy travava ao carregar. Pedir os embeddings em outro formato eliminou a dependência.

Limitações: são 27 perguntas escritas por mim, o juiz é um LLM (li os vereditos negativos) e nada disso substitui um profissional de SST.

Código, testes e avaliação: https://github.com/oiagocunha/nr-assistente

#InteligenciaArtificial #LLM #RAG #MCP #SegurancaDoTrabalho #Python

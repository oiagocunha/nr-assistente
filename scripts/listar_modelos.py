"""Lista os modelos disponíveis para a chave configurada.

Uso: python -m scripts.listar_modelos
"""

from nr_assistente.config import cliente_openai

for modelo in sorted(m.id for m in cliente_openai().models.list()):
    print(modelo)

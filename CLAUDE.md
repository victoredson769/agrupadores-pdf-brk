# agrupadores-pdf-brk

Automacao (Playwright, Python) que baixa 3 PDFs por agrupador do dia no Sankhya
(brk.sankhyacloud.com.br): Mapa de Impressao, Mapa de Fabricacao e Pedido de
Producao ver2 (Portal de Vendas).

## Comandos
- Setup (ja feito): `python -m venv .venv` e `.venv\Scripts\python.exe -m pip install playwright`
  (usa o Chrome instalado, sem baixar navegador do Playwright)
- Gravar um fluxo: `.venv\Scripts\python.exe gravar.py`
- Rodar o lote: `.venv\Scripts\python.exe baixar_pdfs.py` (le `agrupadores.txt`) ou `... baixar_pdfs.py 8400 8401`

## Convencoes
- Saida: `saida/AAAA-MM-DD/agrupador_N/{mapa_impressao,mapa_fabricacao,pedido_producao_v2}.pdf`
- Nunca sobrescreve: se o PDF ja existe, pula.
- Login manual (usuario + 2FA) no navegador; nenhuma senha no codigo. Perfil em `.perfil/` (nao versionar/compartilhar).
- Falha em um relatorio nao interrompe o lote; falhas listadas no fim.

## Modo em massa
- Colar os numeros em `agrupadores.txt` (qualquer separador) e rodar `baixar_pdfs.py`, ou passar na linha de comando.
- Cada relatorio tem 2 tentativas; falha em um nao para o lote. PDF ja baixado e pulado (da pra repetir o lote).
- Ao final grava `saida/<dia>/resumo.csv` e `saida/<dia>/repetir_falhas.txt`.
- Capturas de tela em `saida/<dia>/debug/` so sao salvas quando algo falha.

## Pendencias
- Funcoes `baixar_*` preenchidas a partir da gravacao de 10/11/2026, ainda nao testadas. Validar com o agrupador 8400.
- Portal de Vendas: seletores do filtro e do menu "PED" (nth(2)) sao fragéis (classes Angular); confirmar que "PED" = Pedido de Producao ver2.
- Nunca colar gravacoes do codegen em chats/arquivos sem remover a senha (a gravacao inclui o que e digitado).

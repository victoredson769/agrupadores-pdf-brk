# agrupadores-pdf-brk

Automacao (Python + Playwright) para baixar os PDFs de cada agrupador no Sankhya e imprimir as etiquetas.

## Instalar em um computador novo (Windows)

Pre-requisitos: Python 3.10+, Git e Google Chrome instalados.

```
git clone https://github.com/victoredson769/agrupadores-pdf-brk.git
cd agrupadores-pdf-brk
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

O script usa o Chrome instalado (nao baixa navegador do Playwright).
Para imprimir: SumatraPDF (portatil em `ferramentas\SumatraPDF.exe`) ou Adobe Acrobat/Reader.

## Uso

```
.venv\Scripts\python.exe baixar_pdfs.py 8400 8401
.venv\Scripts\python.exe imprimir_etiquetas.py 10211 10212
.venv\Scripts\python.exe imprimir_etiquetas.py 10211 --simular     # so gera o PDF, nao imprime
.venv\Scripts\python.exe imprimir_etiquetas.py 10211 --impressora "Nome da impressora"
```

Sem numeros na linha de comando, le `agrupadores.txt` (crie o arquivo: um numero por linha, `#` comenta).

## Primeiro uso

- O login no Sankhya e manual (usuario + 2FA) no Chrome aberto pelo script; ele guarda a sessao em `.perfil/` (local, nao vai para o GitHub). Faca login uma vez em cada computador.
- Ajuste `IMPRESSORA` no topo de `imprimir_etiquetas.py` (ou use `--impressora`) para o nome exato da impressora daquele computador.
- Saida em `saida/AAAA-MM-DD/`. Nunca sobrescreve PDF e nao reimprime agrupador ja registrado em `impressas.csv`.

## Seguranca

Nao ha senha nem token no codigo. Nunca commite `.perfil/`, gravacoes do codegen (`gravacao_*.py`) nem tokens (`AGRUPADORES_UPLOAD_TOKEN` e variavel de ambiente).

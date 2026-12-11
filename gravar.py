"""
Abre o Chrome (mesmo perfil do baixar_pdfs.py) e o gravador do Playwright.
Voce faz o passo a passo de UM relatorio, para UM agrupador, e o codigo dos
cliques aparece na janela 'Playwright Inspector'. Copie e me mande.

Uso:  .venv\\Scripts\\python.exe gravar.py
"""
from pathlib import Path
from playwright.sync_api import sync_playwright

URL_SANKHYA = "https://brk.sankhyacloud.com.br/mge/system.jsp"
PERFIL = Path(__file__).parent / ".perfil"

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PERFIL), channel="chrome", headless=False, accept_downloads=True
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(URL_SANKHYA)
    page.pause()   # abre o Inspector: clique em 'Record' e faca o fluxo
    ctx.close()

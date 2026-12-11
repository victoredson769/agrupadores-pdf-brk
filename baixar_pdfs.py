"""
BRK - Baixa os 3 PDFs de cada agrupador no Sankhya.

Uso:
    .venv\\Scripts\\python.exe baixar_pdfs.py            # le agrupadores.txt
    .venv\\Scripts\\python.exe baixar_pdfs.py 8400 8401  # ou passa na linha de comando

Saida: saida/<AAAA-MM-DD>/agrupador_<N>/
    mapa_impressao.pdf, mapa_fabricacao.pdf, pedido_producao_v2.pdf

Login: o script abre o Chrome, voce entra no Sankhya (e 2FA, se houver) e
aperta ENTER no terminal. O perfil fica em .perfil/ (nao guarda senha no codigo).

STATUS: passos preenchidos a partir da gravacao de 10/11/2026, AINDA NAO TESTADOS.
Antes de rodar, deixe abertas no Sankhya as abas: Mapa de Producao - Impressao,
Mapa de Producao - Fabricacao e Portal de Vendas.
"""
import re
import sys
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright, Page, TimeoutError as PlaywrightTimeout

URL_SANKHYA = "https://brk.sankhyacloud.com.br/mge/system.jsp"
RAIZ = Path(__file__).parent
PERFIL = RAIZ / ".perfil"
SAIDA = RAIZ / "saida" / date.today().isoformat()


def ler_agrupadores() -> list[str]:
    """Numeros vindos da linha de comando ou de agrupadores.txt.
    Aceita separados por espaco, virgula, ponto e virgula ou linha; ignora duplicados
    e linhas de comentario (#) do arquivo."""
    if len(sys.argv) > 1:
        texto = " ".join(sys.argv[1:])
    else:
        arq = RAIZ / "agrupadores.txt"
        linhas = arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []
        texto = "\n".join(l for l in linhas if not l.strip().startswith("#"))
    return list(dict.fromkeys(re.findall(r"\d+", texto)))


# ----------------------------------------------------------------------
# PASSOS POR TELA - preencher com os cliques gravados (gravar.py).
# Cada funcao recebe a pagina, o agrupador e o caminho do PDF de destino.
# ----------------------------------------------------------------------
def _frame(page: Page, titulo: str):
    """Iframe da aba aberta no Sankhya, pelo titulo da aba."""
    loc = page.locator(f'iframe[title="{titulo}"]')
    if loc.count() == 0:
        raise RuntimeError(f"Aba '{titulo}' nao esta aberta no Sankhya. Abra as 3 telas antes de rodar.")
    return loc.content_frame


def _diagnostico(page: Page, nome: str, extra: Page | None = None) -> None:
    """Salva screenshot + lista de frames/botoes em saida/debug para entender falhas."""
    pasta = SAIDA / "debug"
    pasta.mkdir(parents=True, exist_ok=True)
    linhas = []
    for rotulo, pg in (("principal", page), ("popup", extra)):
        if pg is None or pg.is_closed():
            continue
        try:
            pg.screenshot(path=str(pasta / f"{nome}_{rotulo}.png"))
        except Exception as e:
            linhas.append(f"[{rotulo}] screenshot falhou: {e}")
        linhas.append(f"[{rotulo}] url={pg.url}")
        for i, fr in enumerate(pg.frames):
            try:
                botoes = fr.get_by_role("button").all_inner_texts()[:15]
                linhas.append(f"  frame {i} url={fr.url[:120]} botoes={botoes}")
            except Exception as e:
                linhas.append(f"  frame {i} erro: {e}")
    (pasta / f"{nome}.txt").write_text("\n".join(linhas), encoding="utf-8")


def _achar_botao_baixar(popup: Page, tempo_s: int = 60):
    """Procura o botao Baixar em qualquer frame do popup (ate tempo_s segundos)."""
    padrao = re.compile(r"baixar|download", re.I)
    for _ in range(tempo_s * 2):
        for fr in popup.frames:
            loc = fr.get_by_role("button", name=padrao)
            if loc.count() > 0:
                return loc.first
        popup.wait_for_timeout(500)
    raise RuntimeError("botao Baixar nao apareceu no visualizador")


def _baixar_do_popup(popup: Page, destino: Path, nome_diag: str = "popup", page: Page | None = None) -> None:
    """No visualizador do relatorio (popup), clica em Baixar e salva o PDF em destino."""
    try:
        popup.wait_for_load_state()
        botao = _achar_botao_baixar(popup)
        with popup.expect_download(timeout=60_000) as dl:
            botao.click()
        dl.value.save_as(destino)
    except Exception:
        _diagnostico(page or popup, nome_diag, popup)
        try:
            popup.close()
        except Exception:
            pass
        raise
    try:
        popup.close()
    except Exception:   # o visualizador pode ja ter se fechado sozinho
        pass


def _mapa_producao(page: Page, titulo: str, agrupador: str, destino: Path) -> None:
    nome_diag = f"{titulo[:25]}_{agrupador}".replace(" ", "_")
    try:
        page.get_by_text(titulo).first.click()          # traz a aba para frente
        f = _frame(page, titulo)
        f.get_by_role("textbox").click()
        f.get_by_role("textbox").fill(agrupador)
        _diagnostico(page, f"{nome_diag}_antes_clique")   # estado da tela antes de Visualizar Relatorio
        with page.expect_popup() as popup_info:
            f.get_by_role("button", name="Visualizar Relatório").click()
    except Exception as e:
        _diagnostico(page, f"{nome_diag}_falha")
        with open(SAIDA / "debug" / f"{nome_diag}_falha.txt", "a", encoding="utf-8") as arq:
            arq.write(f"\nERRO: {e!r}\n")
        raise
    _baixar_do_popup(popup_info.value, destino, nome_diag, page)


def baixar_mapa_impressao(page: Page, agrupador: str, destino: Path) -> None:
    _mapa_producao(page, "Mapa de Produção - Impressão", agrupador, destino)


def baixar_mapa_fabricacao(page: Page, agrupador: str, destino: Path) -> None:
    _mapa_producao(page, "Mapa de Produção - Fabricação", agrupador, destino)


def _selecionar_todos(f, page: Page, agrupador: str) -> int:
    """Espera a grade terminar de carregar e seleciona TODOS os pedidos (Ctrl+A).
    Devolve quantas linhas ficaram marcadas (so informativo; nao interrompe o processo)."""
    linhas = f.locator(".ag-center-cols-container .ag-row")
    selecionadas = f.locator(".ag-center-cols-container .ag-row.ag-row-selected")

    # 1) Espera o numero de linhas estabilizar (grade carrega aos poucos)
    anterior, estavel = -1, 0
    for _ in range(40):                       # ate ~20 s
        atual = linhas.count()
        estavel = estavel + 1 if (atual == anterior and atual > 0) else 0
        if estavel >= 4:                      # 2 s sem mudar
            break
        anterior = atual
        page.wait_for_timeout(500)

    # 2) Seleciona tudo (Ctrl+A) e segue. A contagem e so informativa: nao bloqueia o fluxo.
    celula = f.locator(".ag-cell").first
    celula.click()
    celula.press("ControlOrMeta+a")
    page.wait_for_timeout(700)
    return selecionadas.count()


def _botao_visualizar_visivel(page: Page):
    """Botao 'Visualizar Relatorio' VISIVEL em qualquer frame, exceto nas abas dos Mapas de
    Producao (Impressao/Fabricacao), que tem o mesmo botao. Nao usa 'frames que ja existiam':
    com varios agrupadores seguidos a tela do Pedido de Producao ver2 ja existe da rodada
    anterior (so fica escondida) e precisa ser reconhecida de novo."""
    for fr in page.frames:
        try:
            titulo = fr.frame_element().get_attribute("title") or ""
        except Exception:
            titulo = ""
        if "Mapa de Produ" in titulo:
            continue
        try:
            loc = fr.get_by_role("button", name="Visualizar Relatório")
            for i in range(loc.count()):
                if loc.nth(i).is_visible():
                    return loc.nth(i)
        except Exception:
            continue
    return None


# Item do menu de impressao: "PEDIDO DE PRODUÇÃO VER 2" (o marrom). NAO e o "PED" nem o de remessa.
ITEM_MENU_PEDIDO_PRODUCAO = re.compile(r"PEDIDO\s+DE\s+PRODU\S{1,3}O\s+VER\s*2", re.I)


def _clicar_ped(page: Page, f, agrupador: str) -> None:
    """Abre os menus suspensos da barra de ferramentas do Portal, um por vez, ate achar o item
    'PEDIDO DE PRODUCAO VER 2' VISIVEL, e clica nele. Nao depende de posicao (nth)."""
    toggles = f.locator(".btn.btn-default.dropdown-toggle.ng-isolate-scope")
    n = toggles.count()
    for i in range(n):
        try:
            toggles.nth(i).click(timeout=3_000)
        except Exception:
            continue
        for _ in range(6):                           # ate ~3 s para o menu aparecer
            page.wait_for_timeout(500)
            itens = f.get_by_text(ITEM_MENU_PEDIDO_PRODUCAO)
            for j in range(itens.count()):
                if itens.nth(j).is_visible():
                    nome = " ".join(itens.nth(j).inner_text().split())
                    itens.nth(j).click()
                    print(f"[{agrupador}] clicou em '{nome}' (menu {i + 1}/{n})")
                    return
        try:
            page.keyboard.press("Escape")            # fecha esse menu e tenta o proximo
            page.wait_for_timeout(300)
        except Exception:
            pass
    _diagnostico(page, f"portal_{agrupador}_sem_PED")
    raise RuntimeError(f"item 'PEDIDO DE PRODUCAO VER 2' nao apareceu em nenhum dos {n} menus da barra de ferramentas")


def _abrir_ped_e_visualizar(page: Page, f, agrupador: str, espera_s: int = 60) -> Page:
    """Clica em 'PED' (Pedido de Producao ver2) com os pedidos selecionados, espera a tela do
    relatorio abrir e SEMPRE clica em 'Visualizar Relatorio'. Devolve o popup do visualizador.
    Se o Sankhya abrir o popup direto (sem a tela intermediaria), usa esse popup."""
    popups: list[Page] = []
    def ao_abrir_popup(novo: Page) -> None:      # funcao propria: o Playwright nao aceita list.append
        popups.append(novo)

    page.on("popup", ao_abrir_popup)
    try:
        _clicar_ped(page, f, agrupador)

        clicou = False
        for _ in range(espera_s * 2):
            if popups:                       # abriu direto, sem tela intermediaria
                break
            if not clicou:
                botao = _botao_visualizar_visivel(page)
                if botao is not None:
                    botao.click()
                    clicou = True
                    print(f"[{agrupador}] Pedido de Producao ver2: clicou em Visualizar Relatorio")
            page.wait_for_timeout(500)
        if not popups:
            raise RuntimeError("Pedido de Producao ver2: nem o botao 'Visualizar Relatorio' "
                               "nem o visualizador apareceram")
        return popups[0]
    finally:
        try:
            page.remove_listener("popup", ao_abrir_popup)
        except Exception:
            pass


def baixar_pedido_producao_v2(page: Page, agrupador: str, destino: Path) -> None:
    # Portal de Vendas: filtra pelo agrupador, seleciona todos os pedidos e
    # imprime o modelo "PED" (Pedido de Producao ver2). Seletores vieram da
    # gravacao; o menu "PED" (nth(2)) e o campo de filtro precisam ser validados.
    try:
        page.get_by_text("Portal de Vendas").first.click()
        f = _frame(page, "Portal de Vendas")
        # Pre-requisito: filtro personalizado "Agrupador por OP-Impressao" ligado (verde)
        # no painel esquerdo. O "Aplicar" da lateral abre o dialogo "Informe os parametros".
        f.get_by_role("button", name="Aplicar", exact=True).first.click()
        dialogo = f.locator('div[role="dialog"]').filter(has_text="Informe os parâmetros")
        dialogo.wait_for(state="visible")
        campo = dialogo.locator("input.form-control").first
        campo.click()
        campo.fill(agrupador)
        dialogo.get_by_role("button", name="Aplicar", exact=True).click()
        dialogo.wait_for(state="hidden")
        celula = f.locator(".ag-cell").first
        try:
            celula.wait_for(state="visible", timeout=20_000)    # espera a grade carregar
        except PlaywrightTimeout:
            raise RuntimeError("grade do Portal de Vendas vazia (agrupador sem pedidos no filtro?)")
        n_sel = _selecionar_todos(f, page, agrupador)
        print(f"[{agrupador}] Portal de Vendas: {n_sel} pedido(s) selecionado(s)")
        popup = _abrir_ped_e_visualizar(page, f, agrupador)
    except Exception as e:
        _diagnostico(page, f"portal_{agrupador}_falha")
        with open(SAIDA / "debug" / f"portal_{agrupador}_falha.txt", "a", encoding="utf-8") as arq:
            arq.write(f"\nERRO: {e!r}\n")          # mensagem completa para diagnostico
        raise
    _baixar_do_popup(popup, destino, f"portal_{agrupador}_popup", page)


RELATORIOS = [
    ("mapa_impressao.pdf", baixar_mapa_impressao),
    ("mapa_fabricacao.pdf", baixar_mapa_fabricacao),
    ("pedido_producao_v2.pdf", baixar_pedido_producao_v2),
]


def _limpar(page: Page) -> None:
    """Apos uma falha: fecha popups soltos e dialogos abertos para a proxima tentativa."""
    for pg in page.context.pages:
        if pg is not page:
            try:
                pg.close()
            except Exception:
                pass
    try:
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
    except Exception:
        pass


def _tentar(page: Page, ag: str, nome: str, fn, destino: Path, tentativas: int = 2) -> str | None:
    """Roda um relatorio com ate `tentativas` tentativas. Devolve None se OK, ou a mensagem do erro."""
    erro = None
    for n in range(1, tentativas + 1):
        try:
            _limpar(page)             # garante que nenhuma aba/popup anterior ficou aberta
            page.bring_to_front()
            fn(page, ag, destino)
            return None
        except Exception as e:
            erro = str(e).splitlines()[0] if str(e) else type(e).__name__
            print(f"[{ag}] {nome}: tentativa {n}/{tentativas} falhou - {erro}")
            if destino.exists():          # nunca deixa PDF incompleto
                destino.unlink()
            _limpar(page)
    return erro


def main() -> None:
    agrupadores = ler_agrupadores()
    if not agrupadores:
        sys.exit("Nenhum agrupador. Preencha agrupadores.txt ou passe na linha de comando.")
    print(f"{len(agrupadores)} agrupador(es): {', '.join(agrupadores)}")
    print(f"Pasta de saida: {SAIDA}\n")

    resultado: dict[str, dict[str, str]] = {}   # agrupador -> {pdf: OK/JA EXISTIA/erro}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PERFIL), channel="chrome", headless=False, accept_downloads=True
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL_SANKHYA)
        input("Faca login no Sankhya, abra as 3 abas (Mapa Impressao, Mapa Fabricacao, "
              "Portal de Vendas) e aperte ENTER aqui... ")

        for i, ag in enumerate(agrupadores, 1):
            print(f"--- Agrupador {ag} ({i}/{len(agrupadores)}) ---")
            pasta = SAIDA / f"agrupador_{ag}"
            pasta.mkdir(parents=True, exist_ok=True)
            resultado[ag] = {}
            for nome, fn in RELATORIOS:
                destino = pasta / nome
                if destino.exists():
                    print(f"[{ag}] {nome}: ja existe, pulando")
                    resultado[ag][nome] = "JA EXISTIA"
                    continue
                erro = _tentar(page, ag, nome, fn, destino)
                if erro is None:
                    print(f"[{ag}] {nome}: OK")
                    resultado[ag][nome] = "OK"
                else:
                    print(f"[{ag}] {nome}: FALHOU - {erro}")
                    resultado[ag][nome] = f"FALHOU: {erro}"
        ctx.close()

    # Resumo final + arquivos para conferir/repetir
    com_falha = [ag for ag, r in resultado.items() if any(v.startswith("FALHOU") for v in r.values())]
    linhas_csv = ["agrupador;" + ";".join(n for n, _ in RELATORIOS)]
    for ag, r in resultado.items():
        linhas_csv.append(ag + ";" + ";".join(r.get(n, "") for n, _ in RELATORIOS))
    SAIDA.mkdir(parents=True, exist_ok=True)
    (SAIDA / "resumo.csv").write_text("\n".join(linhas_csv), encoding="utf-8-sig")
    (SAIDA / "repetir_falhas.txt").write_text("\n".join(com_falha), encoding="utf-8")

    total = len(resultado) * len(RELATORIOS)
    falhas = sum(v.startswith("FALHOU") for r in resultado.values() for v in r.values())
    print(f"\n=== Concluido: {total - falhas}/{total} PDFs ok ===")
    if com_falha:
        print(f"Agrupadores com falha ({len(com_falha)}): {', '.join(com_falha)}")
        print(f"Para repetir so os que falharam, copie os numeros de {SAIDA / 'repetir_falhas.txt'}"
              " para agrupadores.txt e rode de novo (o que ja baixou e pulado).")
    print(f"Resumo: {SAIDA / 'resumo.csv'}")


if __name__ == "__main__":
    main()

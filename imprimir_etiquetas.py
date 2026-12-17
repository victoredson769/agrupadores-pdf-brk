"""
BRK - Gera e imprime as etiquetas do relatorio Sankhya
"Etiqueta de Produtos por Mapa de Producao Ver 4" para cada agrupador.

Uso:
    .venv\\Scripts\\python.exe imprimir_etiquetas.py 10211 10212     # gera + imprime
    .venv\\Scripts\\python.exe imprimir_etiquetas.py                 # le agrupadores.txt
    .venv\\Scripts\\python.exe imprimir_etiquetas.py 10211 --simular # so PDF, NAO imprime
    .venv\\Scripts\\python.exe imprimir_etiquetas.py 10211 --impressora "Outra impressora"

Saida: saida/<AAAA-MM-DD>/etiquetas/agrupador_<N>.pdf  e  .../etiquetas/impressas.csv

Regras:
- Nunca sobrescreve PDF. Se o PDF ja existe e o agrupador consta em impressas.csv, PULA
  (evita reimprimir etiqueta por engano). PDF existente mas nao impresso: so imprime.
- --simular (ou --so-pdf): baixa/gera o PDF, mostra o comando de impressao, NAO imprime
  e NAO grava no impressas.csv.
- Impressao silenciosa: SumatraPDF (-print-to) se encontrado; senao Adobe Acrobat (/t).
- Falha em um agrupador nao para o lote; 2 tentativas; screenshots so na falha.

Login: igual ao baixar_pdfs.py (perfil em .perfil/, login manual, sem senha no codigo).
A tela "Etiqueta de Produtos por Mapa de Producao Ver 4" pode ja estar aberta no Sankhya;
se nao estiver, o script tenta abrir pela busca Pesquisar.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).parent
PERFIL = RAIZ / ".perfil"
URL_SANKHYA = "https://brk.sankhyacloud.com.br/mge/system.jsp"
DIA = date.today().isoformat()
PASTA = RAIZ / "saida" / DIA / "etiquetas"
LOG_IMPRESSAS = PASTA / "impressas.csv"

# Nome da impressora (exato, como no Windows). Ordem: --impressora > variavel de ambiente
# AGRUPADORES_IMPRESSORA > config.local.json ({"impressora": "..."}, nao vai para o GitHub;
# veja config.exemplo.json) > a unica impressora Honeywell/PC42 instalada no computador.
ARQ_CONFIG = RAIZ / "config.local.json"
# Parametros do SumatraPDF (-print-settings). "fit" ajusta a pagina ao rotulo; troque por
# "noscale" se a etiqueta sair reduzida. Veja: SumatraPDF -help
SUMATRA_SETTINGS = "fit"
# Onde procurar o SumatraPDF (sem instalar nada: pode ser a versao portatil em ferramentas\)
SUMATRA_CANDIDATOS = [
    RAIZ / "ferramentas" / "SumatraPDF.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "SumatraPDF" / "SumatraPDF.exe",
    Path(r"C:\Program Files\SumatraPDF\SumatraPDF.exe"),
    Path(r"C:\Program Files (x86)\SumatraPDF\SumatraPDF.exe"),
]
ACROBAT_CANDIDATOS = [
    Path(r"C:\Program Files\Adobe\Acrobat DC\Acrobat\Acrobat.exe"),
    Path(r"C:\Program Files (x86)\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe"),
    Path(r"C:\Program Files\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe"),
]

TITULO_TELA = "Etiqueta de Produtos por Ma"          # prefixo do titulo do iframe/aba
NOME_TELA = re.compile(r"Etiqueta de Produtos por Mapa", re.I)


# ----------------------------------------------------------------------
# Argumentos / agrupadores
# ----------------------------------------------------------------------
def ler_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Gera e imprime etiquetas por agrupador.")
    ap.add_argument("agrupadores", nargs="*", help="numeros dos agrupadores (senao le agrupadores.txt)")
    ap.add_argument("--simular", "--so-pdf", dest="simular", action="store_true",
                    help="gera o PDF mas NAO imprime (nem registra em impressas.csv)")
    ap.add_argument("--impressora", default=None,
                    help="nome exato da impressora (padrao: config.local.json ou deteccao automatica)")
    args = ap.parse_args()
    args.impressora = resolver_impressora(args.impressora, args.simular)
    return args


def _impressoras_windows() -> list[str]:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Printer | Select-Object -ExpandProperty Name) -join \"`n\""],
            capture_output=True, text=True, timeout=30)
        return [l.strip() for l in r.stdout.splitlines() if l.strip()]
    except Exception:
        return []


def resolver_impressora(arg: str | None, simular: bool) -> str:
    """Define a impressora: argumento, variavel de ambiente, config.local.json ou deteccao."""
    if arg:
        return arg
    if os.environ.get("AGRUPADORES_IMPRESSORA"):
        return os.environ["AGRUPADORES_IMPRESSORA"]
    if ARQ_CONFIG.exists():
        try:
            nome = json.loads(ARQ_CONFIG.read_text(encoding="utf-8-sig")).get("impressora", "")
        except Exception as e:
            sys.exit(f"ERRO: {ARQ_CONFIG.name} invalido ({e})")
        if nome:
            return nome
    todas = _impressoras_windows()
    candidatas = [n for n in todas if re.search(r"honeywell|pc42", n, re.I)]
    if len(candidatas) == 1:
        return candidatas[0]
    if simular:
        return "(impressora nao configurada)"
    sys.exit("ERRO: impressora nao configurada. Crie config.local.json com "
             '{"impressora": "NOME EXATO"} (copie de config.exemplo.json) ou use --impressora.\n'
             "Impressoras neste computador:\n  " + "\n  ".join(todas or ["(nao consegui listar)"]))


def ler_agrupadores(args: argparse.Namespace) -> list[str]:
    """Numeros da linha de comando ou de agrupadores.txt (igual ao baixar_pdfs.py)."""
    if args.agrupadores:
        texto = " ".join(args.agrupadores)
    else:
        arq = RAIZ / "agrupadores.txt"
        linhas = arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []
        texto = "\n".join(l for l in linhas if not l.strip().startswith("#"))
    return list(dict.fromkeys(re.findall(r"\d+", texto)))


# ----------------------------------------------------------------------
# Log de impressas
# ----------------------------------------------------------------------
def ja_impresso(ag: str) -> bool:
    if not LOG_IMPRESSAS.exists():
        return False
    with open(LOG_IMPRESSAS, encoding="utf-8-sig", newline="") as f:
        return any(l.get("agrupador") == ag for l in csv.DictReader(f, delimiter=";"))


def registrar_impressao(ag: str, pdf: Path, impressora: str, metodo: str) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    novo = not LOG_IMPRESSAS.exists()
    with open(LOG_IMPRESSAS, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(["agrupador", "data_hora", "impressora", "metodo", "pdf"])
        w.writerow([ag, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), impressora, metodo, pdf.name])


def _registrar_seguro(ag: str, pdf: Path, impressora: str, metodo: str) -> None:
    """Registra em impressas.csv sem nunca derrubar o lote. Se o CSV estiver travado (ex.:
    aberto no Excel), grava em impressas_PENDENTE_<hora>.csv e avisa em voz alta."""
    try:
        registrar_impressao(ag, pdf, impressora, metodo)
    except Exception as e:
        alt = LOG_IMPRESSAS.with_name(f"impressas_PENDENTE_{datetime.now():%H%M%S}.csv")
        try:
            with open(alt, "a", encoding="utf-8-sig", newline="") as f:
                csv.writer(f, delimiter=";").writerow(
                    [ag, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), impressora, metodo, pdf.name])
        except Exception:
            pass
        print(f"  !!! ATENCAO: nao consegui gravar {LOG_IMPRESSAS.name} ({e!r}). "
              f"Registro salvo em {alt.name} - junte ao impressas.csv depois.")

# ----------------------------------------------------------------------
# Impressao silenciosa (Windows)
# ----------------------------------------------------------------------
def _primeiro_existente(caminhos: list[Path]) -> Path | None:
    return next((c for c in caminhos if c.is_file()), None)


def montar_comando(pdf: Path, impressora: str) -> tuple[list[str], str]:
    """Devolve (comando, metodo). Prefere SumatraPDF; senao Adobe Acrobat/Reader (/t)."""
    suma = _primeiro_existente(SUMATRA_CANDIDATOS)
    if suma is None and shutil.which("SumatraPDF"):
        suma = Path(shutil.which("SumatraPDF"))
    if suma is not None:
        return [str(suma), "-print-to", impressora, "-print-settings", SUMATRA_SETTINGS,
                "-silent", "-exit-when-done", str(pdf)], "SumatraPDF"
    acro = _primeiro_existente(ACROBAT_CANDIDATOS)
    if acro is not None:
        return [str(acro), "/t", str(pdf), impressora], "Acrobat"
    raise RuntimeError(
        "nenhum programa de impressao silenciosa encontrado. Coloque o SumatraPDF portatil em "
        f"{RAIZ / 'ferramentas' / 'SumatraPDF.exe'} (ou instale o Acrobat Reader).")


def impressora_existe(nome: str) -> bool:
    todas = _impressoras_windows()
    return nome in todas if todas else True   # nao conseguiu listar: deixa o comando dizer


def imprimir(pdf: Path, impressora: str, ao_disparar=None) -> str:
    """Envia o PDF para a impressora sem dialogo. Devolve o metodo usado; levanta erro se nao
    conseguiu nem iniciar o programa de impressao.

    `ao_disparar(metodo)` e chamado IMEDIATAMENTE depois que o processo de impressao foi
    iniciado (antes de esperar ele terminar): e ali que o agrupador e registrado em
    impressas.csv. Assim o registro nao depende de o Acrobat/Sumatra encerrar nem de a janela
    do script continuar aberta. stdout/stderr vao para DEVNULL (sem pipes herdados pelo
    Acrobat, que podiam travar a espera)."""
    if not impressora_existe(impressora):
        raise RuntimeError(f"impressora '{impressora}' nao encontrada no Windows")
    cmd, metodo = montar_comando(pdf, impressora)
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    if ao_disparar:
        ao_disparar(metodo)                       # registra ANTES de esperar
    try:
        codigo = proc.wait(timeout=60)
    except subprocess.TimeoutExpired:             # Acrobat nem sempre encerra apos enviar
        return f"{metodo} (sem confirmacao de saida)"
    if codigo != 0:
        print(f"  AVISO: {metodo} retornou codigo {codigo}; confira a impressora "
              f"(o agrupador ja foi registrado em impressas.csv).")
    return metodo

# ----------------------------------------------------------------------
# Sankhya (Playwright)
# ----------------------------------------------------------------------
def _diagnostico(page, nome: str, extra=None) -> None:
    """Screenshot + frames/botoes em saida/<dia>/etiquetas/debug (so chamado em falha)."""
    pasta = PASTA / "debug"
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


def _frame_tela(page):
    """Iframe da tela de etiquetas (titulo comeca com 'Etiqueta de Produtos por Ma'), ou None."""
    loc = page.locator(f'iframe[title^="{TITULO_TELA}"]')
    return loc.first.content_frame if loc.count() > 0 else None


def _abrir_tela(page):
    """Garante a tela aberta e em primeiro plano. Se ja estiver aberta, so traz para frente;
    senao abre por Pesquisar > 'etique' > Etiqueta de Produtos por Mapa de Producao Ver 4."""
    f = _frame_tela(page)
    if f is not None:
        try:
            page.get_by_text(re.compile(r"^Etiqueta de Produtos por Ma")).first.click(timeout=3_000)
        except Exception:
            pass          # aba ja ativa / titulo truncado: segue com o iframe
        return f
    pesquisar = page.get_by_role("button", name=re.compile("Pesquisar", re.I))
    if pesquisar.count() == 0:
        pesquisar = page.get_by_text("Pesquisar", exact=True)
    pesquisar.first.click()
    page.keyboard.type("etique", delay=80)
    page.get_by_text(NOME_TELA).first.click(timeout=15_000)
    page.locator(f'iframe[title^="{TITULO_TELA}"]').first.wait_for(state="attached", timeout=30_000)
    f = _frame_tela(page)
    if f is None:
        raise RuntimeError("tela de etiquetas nao abriu")
    return f


def _preencher_agrupador(f, agrupador: str) -> None:
    campo = f.get_by_label(re.compile("Agrupador", re.I))
    if campo.count() == 0:
        campo = f.get_by_role("textbox")          # fallback: primeiro campo (Agrupador)
    campo.first.click()
    campo.first.fill(agrupador)


def _achar_botao_baixar(popup, tempo_s: int = 60):
    padrao = re.compile(r"baixar|download", re.I)
    for _ in range(tempo_s * 2):
        for fr in popup.frames:
            loc = fr.get_by_role("button", name=padrao)
            if loc.count() > 0:
                return loc.first
        popup.wait_for_timeout(500)
    raise RuntimeError("botao Baixar nao apareceu no visualizador (PDF expira em 5 min)")


def _salvar_pdf(popup, tmp: Path) -> None:
    """Salva o PDF do visualizador em tmp: botao Baixar; se nao houver, baixa a URL do popup."""
    popup.wait_for_load_state()
    try:
        botao = _achar_botao_baixar(popup, tempo_s=20)
        with popup.expect_download(timeout=60_000) as dl:
            botao.click()
        dl.value.save_as(tmp)
    except Exception:
        resp = popup.context.request.get(popup.url)
        if not resp.ok:
            raise
        tmp.write_bytes(resp.body())
    if not tmp.exists() or tmp.read_bytes()[:5] != b"%PDF-":
        raise RuntimeError("arquivo baixado nao e um PDF valido")


def gerar_pdf(page, agrupador: str, destino: Path) -> None:
    nome = f"etiqueta_{agrupador}"
    tmp = destino.with_suffix(".pdf.tmp")
    popup = None
    try:
        f = _abrir_tela(page)
        _preencher_agrupador(f, agrupador)
        with page.expect_popup(timeout=60_000) as info:
            f.get_by_role("button", name="Visualizar Relatório").click()
        popup = info.value
        _salvar_pdf(popup, tmp)
        tmp.replace(destino)           # nunca deixa PDF incompleto no destino
    except Exception as e:
        _diagnostico(page, f"{nome}_falha", popup)
        with open(PASTA / "debug" / f"{nome}_falha.txt", "a", encoding="utf-8") as arq:
            arq.write(f"\nERRO: {e!r}\n")
        if tmp.exists():
            tmp.unlink()
        raise
    finally:
        if popup is not None:
            try:
                popup.close()
            except Exception:
                pass


def _limpar(page) -> None:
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


def _tentar(fn, descricao: str, tentativas: int = 2, antes=None) -> str | None:
    """Roda fn ate `tentativas` vezes. Devolve None se OK ou a mensagem do erro.
    `antes(n)` roda antes de cada tentativa (n = 1, 2, ...)."""
    erro = None
    for n in range(1, tentativas + 1):
        try:
            if antes:
                antes(n)
            fn()
            return None
        except Exception as e:
            erro = str(e).splitlines()[0] if str(e) else type(e).__name__
            print(f"{descricao}: tentativa {n}/{tentativas} falhou - {erro}")
    return erro


# ----------------------------------------------------------------------
def main() -> None:
    args = ler_args()
    agrupadores = ler_agrupadores(args)
    if not agrupadores:
        sys.exit("Nenhum agrupador. Passe na linha de comando ou preencha agrupadores.txt.")
    PASTA.mkdir(parents=True, exist_ok=True)
    modo = "SIMULAR (nao imprime)" if args.simular else f"IMPRIMIR em '{args.impressora}'"
    print(f"{len(agrupadores)} agrupador(es): {', '.join(agrupadores)}")
    print(f"Modo: {modo}\nPasta: {PASTA}\n")

    if not args.simular:       # falha cedo, antes de abrir navegador, se nao ha como imprimir
        try:
            montar_comando(PASTA / "teste.pdf", args.impressora)
        except RuntimeError as e:
            sys.exit(f"ERRO: {e}")

    resultado: dict[str, str] = {}
    pendentes = []             # agrupadores cujo PDF ainda nao existe
    for ag in agrupadores:
        pdf = PASTA / f"agrupador_{ag}.pdf"
        if pdf.exists() and ja_impresso(ag):
            print(f"[{ag}] PDF existe e ja foi impresso, pulando")
            resultado[ag] = "PULADO (ja impresso)"
        elif not pdf.exists():
            pendentes.append(ag)

    page = ctx = pw = None
    if pendentes:              # so abre o navegador se precisa gerar algum PDF
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        ctx = pw.chromium.launch_persistent_context(
            str(PERFIL), channel="chrome", headless=False, accept_downloads=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL_SANKHYA)
        try:
            input("Faca login no Sankhya (abra a tela 'Etiqueta de Produtos por Mapa de Producao "
                  "Ver 4' se quiser) e aperte ENTER aqui... ")
        except EOFError:       # sem terminal (rodado por bot): segue se o perfil ja esta logado
            print("Sem terminal: aguardando o Sankhya carregar com o perfil logado (ate 90s)...")
            page.wait_for_timeout(8000)
            for _ in range(41):
                if page.locator('input[type="password"]').count() == 0:
                    break
                page.wait_for_timeout(2000)
            else:
                sys.exit("ERRO: Sankhya pede login. Faca login uma vez no Chrome do perfil .perfil.")

    try:
        for i, ag in enumerate(agrupadores, 1):
            if ag in resultado:
                continue
            print(f"--- Agrupador {ag} ({i}/{len(agrupadores)}) ---")
            pdf = PASTA / f"agrupador_{ag}.pdf"
            if not pdf.exists():
                def antes(n: int) -> None:
                    _limpar(page)
                    page.bring_to_front()
                    if n > 1:      # Sankhya travou (popup/clique expirou): espera, recarrega
                        page.wait_for_timeout(3000 * n)
                        page.goto(URL_SANKHYA)
                        page.wait_for_timeout(8000)
                erro = _tentar(lambda: gerar_pdf(page, ag, pdf), f"[{ag}] gerar PDF",
                               tentativas=3, antes=antes)
                if erro:
                    resultado[ag] = f"FALHOU (PDF): {erro}"
                    print(f"[{ag}] FALHOU - {erro}")
                    continue
                print(f"[{ag}] PDF salvo: {pdf.name}")
            else:
                print(f"[{ag}] PDF ja existe (nao sobrescreve), falta imprimir")

            if args.simular:
                cmd, metodo = montar_comando(pdf, args.impressora) if _tem_impressao(args.impressora) else (["(sem programa de impressao)"], "-")
                print(f"[{ag}] SIMULAR: nao imprimiu. Comando seria ({metodo}): {subprocess.list2cmdline(cmd)}")
                resultado[ag] = "PDF OK (simulado, nao impresso)"
                continue

            registrado = []

            def ao_disparar(metodo: str) -> None:
                _registrar_seguro(ag, pdf, args.impressora, metodo)
                registrado.append(metodo)

            def enviar() -> None:
                if registrado:        # ja disparou em tentativa anterior: nunca imprime 2x
                    return
                imprimir(pdf, args.impressora, ao_disparar)

            erro = _tentar(enviar, f"[{ag}] imprimir")
            if erro and not registrado:
                resultado[ag] = f"FALHOU (impressao): {erro}"
                print(f"[{ag}] FALHOU - {erro} (PDF mantido; rode de novo para tentar imprimir)")
            else:
                resultado[ag] = "IMPRESSO"
                print(f"[{ag}] IMPRESSO e registrado ({registrado[-1]})")
    finally:
        if ctx is not None:
            ctx.close()
        if pw is not None:
            pw.stop()

    falhas = [ag for ag, r in resultado.items() if r.startswith("FALHOU")]
    print(f"\n=== Concluido: {len(resultado) - len(falhas)}/{len(resultado)} ok ===")
    for ag, r in resultado.items():
        print(f"  {ag}: {r}")
    if falhas:
        print(f"Falhas ({len(falhas)}): {', '.join(falhas)}  -> rode de novo so com esses numeros.")
        sys.exit(1)


def _tem_impressao(impressora: str) -> bool:
    try:
        montar_comando(PASTA / "x.pdf", impressora)
        return True
    except RuntimeError:
        return False


if __name__ == "__main__":
    main()

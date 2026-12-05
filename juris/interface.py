from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import webbrowser

from . import exemplos
from .analise import Achado, analisar_contrato, extrair_processo
from .documentos import Documento, abrir_documento, salvar_peca, validar
from .ia import AssistenteIA, FalhaIA
from .pecas import TIPOS, gerar_minuta
from .pesquisa import buscar_fontes
from .visual import (
    BRANCO, CAMPO, DESTAQUE, ESCURA, FAIXA, FUNDO,
    FONTE, LINHA, MENU_ATIVO, MENU_HOVER, OURO, SERIFA, SUAVE, TEXTO, TEXTO_LATERAL,
    Imagens, aplicar_tema,
)


@dataclass(frozen=True)
class Modulo:
    menu: str
    titulo: str
    descricao: str
    entrada: str
    saida: str
    acao: str
    exemplo: str
    dica_entrada: str
    dica_saida: str


MODULOS = {
    "contrato": Modulo("Análise de contratos", "Análise de contratos",
                       "Encontre cláusulas sensíveis e veja o que conferir em cada trecho.",
                       "Texto do contrato", "Pontos de revisão", "Analisar contrato", exemplos.CONTRATO,
                       "Cole o texto do contrato ou importe um arquivo.",
                       "Os pontos de revisão aparecem aqui depois da análise."),
    "pesquisa": Modulo("Pesquisa jurídica", "Pesquisa jurídica",
                       "Encontre artigos de legislação brasileira e confira o texto oficial.",
                       "Pergunta ou referência", "Fontes encontradas", "Buscar fontes", exemplos.PESQUISA,
                       "Digite uma pergunta ou uma referência, como “art. 319 do CPC”.",
                       "Depois da busca, consulte aqui os resumos e links oficiais."),
    "peca": Modulo("Editor de peças", "Editor de peças jurídicas",
                   "Prepare, revise e exporte uma minuta de peça jurídica.",
                   "Dados do caso", "Minuta editável", "Gerar minuta", exemplos.PECA,
                   "Informe as partes, os fatos, os pedidos e os demais dados disponíveis.",
                   "Escreva aqui, gere uma minuta ou abra um arquivo existente."),
    "processo": Modulo("Extração processual", "Extração processual",
                       "Localize partes, datas, prazos e determinações em documentos processuais.",
                       "Texto do processo", "Informações encontradas", "Extrair informações", exemplos.PROCESSO,
                       "Cole o texto de uma decisão, intimação ou peça dos autos.",
                       "Os dados encontrados aparecem aqui com os trechos de origem."),
}
ARQUIVOS = [("Documentos PDF, Word e texto", ("*.pdf", "*.docx", "*.txt")), ("Todos os arquivos", "*.*")]


@dataclass(frozen=True)
class Bloco:
    titulo: str
    corpo: str = ""
    link: str = ""


class AreaTexto(tk.Frame):
    def __init__(self, pai: tk.Misc, editavel: bool = True, dica: str = "", icone: tk.PhotoImage | None = None):
        super().__init__(pai, bg=LINHA, padx=1, pady=1)
        self.editavel = editavel
        self.fundo = BRANCO if editavel else CAMPO
        self.campo = tk.Text(self, wrap="word", undo=editavel, borderwidth=0, highlightthickness=0,
                             bg=self.fundo, fg=TEXTO, insertbackground=TEXTO, selectbackground="#D5E8DF",
                             selectforeground=TEXTO, font=(FONTE, 11), padx=15, pady=13, spacing1=2,
                             spacing2=2, spacing3=3, width=14, height=6)
        barra = ttk.Scrollbar(self, orient="vertical", command=self.campo.yview)
        self.campo.configure(yscrollcommand=barra.set, state="normal" if editavel else "disabled")
        self.campo.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y", padx=(0, 2), pady=2)
        self.campo.tag_configure("titulo", foreground=DESTAQUE, font=(FONTE, 11, "bold"), spacing1=5, spacing3=4)
        self.campo.tag_configure("link", foreground=DESTAQUE, underline=True, spacing1=4)
        self.campo.bind("<Tab>", self._foco_seguinte)
        self.campo.bind("<Shift-Tab>", self._foco_anterior)
        self.campo.bind("<FocusIn>", lambda evento: self.configure(bg=DESTAQUE))
        self.campo.bind("<FocusOut>", lambda evento: self.configure(bg=LINHA))
        self.aviso = None
        if dica:
            self.aviso = tk.Label(self.campo, text=dica, image=icone or "", compound="top",
                                  bg=self.fundo, fg=SUAVE, font=(FONTE, 10), anchor="w" if editavel else "center",
                                  justify="left" if editavel else "center", pady=0 if editavel else 6)
            self.aviso.bind("<Button-1>", lambda evento: self.campo.focus_set())
            self.campo.bind("<Configure>", self._ajustar_aviso)
            self.campo.bind("<<Modified>>", self._alterado)
            self._ver_aviso()

    def _ajustar_aviso(self, evento) -> None:
        largura = max(60, evento.width - 36)
        self.aviso.configure(wraplength=largura if self.editavel else min(258, largura))

    def _alterado(self, evento) -> None:
        if self.campo.edit_modified():
            self.campo.edit_modified(False)
            self._ver_aviso()

    def _ver_aviso(self) -> None:
        if self.aviso is None:
            return
        if self.campo.compare("1.0", "!=", "end-1c"):
            self.aviso.place_forget()
        elif self.editavel:
            self.aviso.place(x=17, y=15, relwidth=1, width=-36)
        else:
            self.aviso.place(relx=0.5, rely=0.48, anchor="center")

    def _foco_seguinte(self, evento):
        self.campo.tk_focusNext().focus_set()
        return "break"

    def _foco_anterior(self, evento):
        self.campo.tk_focusPrev().focus_set()
        return "break"

    def obter(self) -> str:
        return self.campo.get("1.0", "end-1c")

    def escrever(self, texto: str) -> None:
        self.campo.configure(state="normal")
        self.campo.replace("1.0", "end-1c", texto)
        self.campo.see("1.0")
        self.bloquear(False)
        self._ver_aviso()

    def mostrar(self, blocos: list[Bloco]) -> None:
        self.campo.configure(state="normal")
        self.campo.delete("1.0", "end")
        for tag in self.campo.tag_names():
            if tag.startswith("fonte_"):
                self.campo.tag_delete(tag)
        for indice, bloco in enumerate(blocos):
            self.campo.insert("end", bloco.titulo + "\n", "titulo")
            if bloco.corpo:
                self.campo.insert("end", bloco.corpo + "\n")
            if bloco.link:
                tag = f"fonte_{indice}"
                self.campo.insert("end", "Abrir texto oficial no Planalto\n", ("link", tag))
                self.campo.tag_bind(tag, "<Button-1>", lambda evento, url=bloco.link: webbrowser.open_new_tab(url))
                self.campo.tag_bind(tag, "<Enter>", lambda evento: self.campo.configure(cursor="hand2"))
                self.campo.tag_bind(tag, "<Leave>", lambda evento: self.campo.configure(cursor="xterm"))
            self.campo.insert("end", "\n")
        self.campo.see("1.0")
        self.bloquear(False)
        self._ver_aviso()

    def bloquear(self, bloqueado: bool) -> None:
        self.campo.configure(state="disabled" if bloqueado or not self.editavel else "normal")


@dataclass
class Painel:
    moldura: tk.Frame
    entrada: AreaTexto
    saida: AreaTexto
    estado: tk.StringVar
    acoes: list[ttk.Widget] = field(default_factory=list)
    documento: Documento | None = None


def _bloco_achado(item: Achado) -> Bloco:
    corpo = f'{item.trecho.referencia} · “{item.trecho.texto}”'
    if item.observacao:
        corpo += "\n" + item.observacao
    return Bloco(item.titulo, corpo)


def _analisar(chave: str, documento: Documento, assistente: AssistenteIA | None) -> tuple[list[Bloco], str]:
    validar(documento)
    if chave == "contrato":
        blocos = [_bloco_achado(item) for item in analisar_contrato(documento)]
        if not blocos:
            blocos = [Bloco("Nenhum termo de triagem encontrado", "Leia o contrato integralmente para conferir outras cláusulas.")]
    else:
        campos = extrair_processo(documento)
        blocos = [Bloco(titulo, "\n".join(f'{item.referencia} · “{item.texto}”' for item in trechos))
                  for titulo, trechos in campos if trechos]
        ausentes = [titulo for titulo, trechos in campos if not trechos]
        if ausentes:
            blocos.append(Bloco("Campos não localizados na triagem", ", ".join(ausentes) + "."))
        blocos.append(Bloco("Conferência de prazos", "As datas e os prazos são transcritos para conferência nos autos."))

    estado = "Triagem concluída. Confira as evidências no documento original."
    if documento.paginas_sem_texto:
        paginas = ", ".join(map(str, documento.paginas_sem_texto))
        blocos.insert(0, Bloco("Páginas sem texto selecionável", f"Páginas {paginas}. Confira-as no PDF ou use OCR."))
    if assistente:
        try:
            adicionais = assistente.contrato(documento) if chave == "contrato" else assistente.processo(documento)
            blocos.append(Bloco("Revisão assistida por IA", "Confira a interpretação de cada trecho.") if adicionais
                          else Bloco("Revisão assistida por IA", "Nenhum trecho adicional pôde ser confirmado no texto."))
            blocos.extend(_bloco_achado(item) for item in adicionais)
        except FalhaIA as erro:
            estado = f"Resultados da triagem local. {erro}"
    return blocos, estado


def _pesquisar(consulta: str, assistente: AssistenteIA | None) -> tuple[list[Bloco], str]:
    if len(consulta) > 2_500:
        raise ValueError("Reduza a consulta para até 2.500 caracteres.")
    fontes = buscar_fontes(consulta)
    if not fontes:
        return [Bloco("Nenhuma fonte localizada", "Experimente um artigo ou assunto do CC, CPC, CDC ou LGPD.")], "Busca concluída."
    blocos = [Bloco(f"[{fonte.identificador}] {fonte.tema}",
                    f"{fonte.lei} · Art. {fonte.artigo}\n{fonte.resumo}", fonte.url) for fonte in fontes]
    estado = f"{len(fontes)} fonte(s) da base demonstrativa. Confira a redação oficial."
    if assistente:
        try:
            nota = assistente.pesquisa(consulta, fontes)
            if nota:
                blocos.insert(0, Bloco("Síntese assistida por IA", nota))
        except FalhaIA as erro:
            estado = f"Fontes locais disponíveis. {erro}"
    return blocos, estado


def _redigir(tipo: str, dados: str, assistente: AssistenteIA | None) -> tuple[str, str]:
    if len(dados) > 200_000:
        raise ValueError("O limite dos dados do caso é de 200 mil caracteres.")
    modelo = gerar_minuta(tipo, dados)
    if assistente:
        try:
            return assistente.redigir(tipo, dados, modelo), "Minuta assistida por IA. Confira fatos, pedidos e campos pendentes."
        except FalhaIA as erro:
            return modelo, f"Modelo local preenchido. {erro}"
    return modelo, "Modelo local preenchido. Edite a minuta no painel à direita."


class Aplicativo:
    def __init__(self, janela: tk.Tk):
        self.janela = janela
        self.janela.title("Juris — Assistente jurídico")
        self.janela.minsize(940, 600)
        tela_largura, tela_altura = janela.winfo_screenwidth(), janela.winfo_screenheight()
        largura = max(940, min(1230, tela_largura - 66))
        altura = max(600, min(680, tela_altura - 84))
        x = max(0, (tela_largura - largura) // 2)
        y = max(0, (tela_altura - altura) // 2 - 15)
        self.janela.geometry(f"{largura}x{altura}+{x}+{y}")
        self.janela.configure(bg=FUNDO)
        self.assistente = AssistenteIA.do_ambiente()
        self.permitir_ia = tk.BooleanVar(janela, value=False)
        self.ocupado = False
        self.paineis: dict[str, Painel] = {}
        self.navegacao: dict[str, tk.Button] = {}
        self.marcadores: dict[str, tk.Frame] = {}
        self.tipo_peca = tk.StringVar(janela, value=TIPOS[0])
        self.imagens = Imagens(janela)
        self.janela.iconphoto(True, self.imagens["marca-128"], self.imagens["marca-48"])
        aplicar_tema(janela)
        self._montar_lateral()

        corpo = tk.Frame(janela, bg=FUNDO)
        corpo.pack(side="left", fill="both", expand=True)
        self._montar_barra(corpo)
        self.principal = tk.Frame(corpo, bg=FUNDO)
        self.principal.pack(fill="both", expand=True)
        self.paginas = {"inicio": self._montar_inicio()}
        for chave, modulo in MODULOS.items():
            painel = self._montar_painel(chave, modulo)
            self.paineis[chave] = painel
            self.paginas[chave] = painel.moldura
        self.ativa = None
        self.mostrar("inicio")

    def _montar_lateral(self) -> None:
        lateral = tk.Frame(self.janela, bg=ESCURA, width=222)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        marca = tk.Frame(lateral, bg=ESCURA)
        marca.pack(fill="x", padx=20, pady=(23, 28))
        tk.Label(marca, image=self.imagens["marca-48"], bg=ESCURA, bd=0).pack(side="left", padx=(0, 9))
        assinatura = tk.Frame(marca, bg=ESCURA)
        assinatura.pack(side="left")
        tk.Label(assinatura, text="Juris", bg=ESCURA, fg=BRANCO, font=(SERIFA, 23, "italic"),
                 padx=0, pady=0).pack(anchor="w")
        tk.Label(assinatura, text="Assistente jurídico", bg=ESCURA, fg=TEXTO_LATERAL, font=(FONTE, 9),
                 padx=0, pady=0).pack(anchor="w")
        tk.Frame(lateral, bg="#2E464B", height=1).pack(fill="x", padx=21, pady=(0, 13))

        rotulos = {"inicio": "Início", **{chave: modulo.menu for chave, modulo in MODULOS.items()}}
        for chave, rotulo in rotulos.items():
            item = tk.Frame(lateral, bg=ESCURA)
            item.pack(fill="x", padx=12, pady=2)
            botao = tk.Button(item, text=f"  {rotulo}", image=self.imagens[f"{chave}-menu"], compound="left",
                              anchor="w", bd=0, relief="flat", padx=12, pady=9, font=(FONTE, 10, "bold"),
                              bg=ESCURA, fg=TEXTO_LATERAL, activebackground=MENU_HOVER, activeforeground=BRANCO,
                              highlightthickness=1, highlightbackground=ESCURA, highlightcolor=OURO,
                              cursor="hand2", command=lambda nome=chave: self.mostrar(nome))
            botao.pack(fill="x")
            botao.bind("<Return>", lambda evento, widget=botao: widget.invoke())
            self.marcadores[chave] = tk.Frame(item, bg=OURO, width=3)
            botao.bind("<Enter>", lambda evento, nome=chave: self._hover_menu(nome, True))
            botao.bind("<Leave>", lambda evento, nome=chave: self._hover_menu(nome, False))
            self.navegacao[chave] = botao

        opcoes = tk.Frame(lateral, bg=MENU_HOVER, highlightthickness=1, highlightbackground="#355158", padx=10, pady=10)
        opcoes.pack(side="bottom", fill="x", padx=15, pady=17)
        # self.botao_ia = tk.Checkbutton(opcoes, text="Usar IA pela OpenAI", variable=self.permitir_ia,
        #                               bg=MENU_HOVER, fg=BRANCO, activebackground=MENU_HOVER,
        #                               activeforeground=BRANCO, selectcolor="#355158", disabledforeground=TEXTO_LATERAL,
        #                               anchor="w", padx=0, highlightbackground=MENU_HOVER, highlightcolor=OURO,
        #                               font=(FONTE, 9, "bold"), command=self._atualizar_modo)
        # self.botao_ia.pack(anchor="w")
        # mensagem = ("Ao ativar, o texto da tarefa é enviado à OpenAI." if self.assistente.chave
        #             else "Configure OPENAI_API_KEY para usar a IA.")
        # if not self.assistente.chave:
        #     self.botao_ia.configure(state="disabled")
        # tk.Label(opcoes, text=mensagem, bg=MENU_HOVER, fg=TEXTO_LATERAL, font=(FONTE, 9), justify="left",
        #          padx=0, wraplength=163).pack(anchor="w", pady=(3, 0))

    def _hover_menu(self, chave: str, entrou: bool) -> None:
        if chave != self.ativa:
            self.navegacao[chave].configure(bg=MENU_HOVER if entrou else ESCURA)

    def _montar_barra(self, pai: tk.Frame) -> None:
        barra = tk.Frame(pai, bg=BRANCO, padx=26, pady=10)
        barra.pack(fill="x")
        tk.Frame(pai, bg=LINHA, height=1).pack(fill="x")
        self.rotulo_inicio = tk.Label(barra, text="Início", bg=BRANCO, fg=TEXTO, font=(FONTE, 11, "bold"), padx=0)
        self.voltar = tk.Button(barra, text="  Início", image=self.imagens["voltar"], compound="left", bd=0,
                                command=lambda: self.mostrar("inicio"), cursor="hand2", font=(FONTE, 10, "bold"),
                                bg=BRANCO, fg=DESTAQUE, activebackground="#F0F6F2", activeforeground=TEXTO,
                                highlightcolor=DESTAQUE, highlightbackground=BRANCO, highlightthickness=1)
        self.voltar.bind("<Return>", lambda evento: self.voltar.invoke())
        modo = tk.Frame(barra, bg="#E8F2EB", padx=9, pady=4)
        modo.pack(side="right")
        ponto = tk.Canvas(modo, width=8, height=8, bg="#E8F2EB", highlightthickness=0)
        ponto.create_oval(0, 0, 7, 7, fill=DESTAQUE, outline="")
        ponto.pack(side="left", padx=(0, 6))
        self.rotulo_modo = tk.Label(modo, bg="#E8F2EB", fg=DESTAQUE, font=(FONTE, 9, "bold"), padx=0, pady=0)
        self.rotulo_modo.pack(side="left")
        self._atualizar_modo()

    def _atualizar_modo(self) -> None:
        self.rotulo_modo.configure(text="IA ativada" if self.permitir_ia.get() else "Modo local")

    def _montar_inicio(self) -> tk.Frame:
        pagina = tk.Frame(self.principal, bg=FUNDO, padx=26, pady=21)
        faixa = tk.Canvas(pagina, bg=FAIXA, height=194, highlightthickness=0, bd=0)
        faixa.pack(fill="x")
        arte = faixa.create_image(0, 97, image=self.imagens["faixa"], anchor="e")
        faixa.create_text(29, 68, text="Espaço de trabalho", font=(SERIFA, 30), fill=BRANCO, anchor="w")
        subtitulo = faixa.create_text(32, 125, text="Escolha um módulo para trabalhar com seus documentos ou testar um exemplo fictício.",
                                      width=377, font=(FONTE, 11), fill="#DCE8E7", anchor="w")

        def ajustar_faixa(evento) -> None:
            faixa.coords(arte, evento.width, 97)
            faixa.itemconfigure(subtitulo, width=min(396, evento.width - 230))

        faixa.bind("<Configure>", ajustar_faixa)
        tk.Label(pagina, text="Módulos", bg=FUNDO, fg=TEXTO, font=(FONTE, 15, "bold"), padx=0, pady=0).pack(
            anchor="w", pady=(17, 10))
        grade = tk.Frame(pagina, bg=FUNDO)
        grade.pack(fill="x")
        grade.grid_columnconfigure((0, 1), weight=1, uniform="modulos")
        for indice, (chave, modulo) in enumerate(MODULOS.items()):
            cartao = self._cartao_modulo(grade, chave, modulo)
            linha, coluna = divmod(indice, 2)
            cartao.grid(row=linha, column=coluna, sticky="nsew", padx=(0, 6) if coluna == 0 else (6, 0), pady=(0, 11))
        return pagina

    def _cartao_modulo(self, pai: tk.Frame, chave: str, modulo: Modulo) -> tk.Frame:
        cartao = tk.Frame(pai, bg=BRANCO, highlightthickness=1, highlightbackground=LINHA, padx=14, pady=11)
        cartao.grid_columnconfigure(1, weight=1)
        arte = tk.Label(cartao, bg=BRANCO, image=self.imagens[f"{chave}-tile"], bd=0, cursor="hand2")
        arte.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 11), pady=(4, 0))
        titulo = tk.Button(cartao, text=modulo.menu, bg=BRANCO, fg=TEXTO, anchor="w", padx=0, pady=0,
                           bd=0, highlightthickness=0, activebackground=BRANCO, activeforeground=DESTAQUE,
                           cursor="hand2", font=(FONTE, 12, "bold"), command=lambda: self.mostrar(chave))
        titulo.grid(row=0, column=1, sticky="w")
        detalhe = tk.Label(cartao, text=modulo.descricao, bg=BRANCO, fg=SUAVE, font=(FONTE, 10),
                           justify="left", wraplength=270, anchor="nw", padx=0, pady=0, cursor="hand2")
        detalhe.grid(row=1, column=1, sticky="nsew", pady=(3, 0))
        seta = tk.Label(cartao, image=self.imagens["seta"], bg=BRANCO, bd=0, cursor="hand2")
        seta.grid(row=0, column=2, rowspan=2, sticky="e", padx=(9, 0))

        def ajustar_cartao(evento) -> None:
            detalhe.configure(wraplength=max(135, evento.width - 114))

        def destacar(ativo: bool) -> None:
            fundo = "#F5F9F6" if ativo else BRANCO
            cartao.configure(highlightbackground="#8EB8A4" if ativo else LINHA)
            for parte in (cartao, arte, titulo, detalhe, seta):
                parte.configure(bg=fundo)
            titulo.configure(activebackground=fundo)

        def restaurar(evento) -> None:
            x, y = evento.x_root - cartao.winfo_rootx(), evento.y_root - cartao.winfo_rooty()
            if not (0 <= x < cartao.winfo_width() and 0 <= y < cartao.winfo_height()):
                destacar(titulo.focus_get() == titulo)

        cartao.bind("<Configure>", ajustar_cartao)
        titulo.bind("<Return>", lambda evento: titulo.invoke())
        titulo.bind("<FocusIn>", lambda evento: destacar(True))
        titulo.bind("<FocusOut>", lambda evento: destacar(False))
        for parte in (cartao, arte, titulo, detalhe, seta):
            parte.bind("<Enter>", lambda evento: destacar(True))
            parte.bind("<Leave>", restaurar)
            if parte is not titulo:
                parte.bind("<Button-1>", lambda evento: titulo.invoke())
        return cartao

    def _montar_painel(self, chave: str, modulo: Modulo) -> Painel:
        moldura = tk.Frame(self.principal, bg=FUNDO, padx=26, pady=20)
        cabecalho = tk.Frame(moldura, bg=FUNDO)
        cabecalho.pack(fill="x", pady=(0, 17))
        icone = self.imagens[f"{chave}-tile"]
        tk.Label(cabecalho, bg=FUNDO, image=icone, bd=0).pack(side="left", padx=(0, 11), anchor="n", pady=3)
        rotulos = tk.Frame(cabecalho, bg=FUNDO)
        rotulos.pack(side="left", fill="x", expand=True)
        tk.Label(rotulos, text=modulo.titulo, bg=FUNDO, fg=TEXTO, font=(SERIFA, 26), padx=0, pady=0,
                 anchor="w").pack(fill="x")
        descricao = tk.Label(rotulos, text=modulo.descricao, bg=FUNDO, fg=SUAVE, font=(FONTE, 10),
                             padx=0, pady=0, anchor="w", justify="left")
        descricao.pack(fill="x", pady=(4, 0))
        rotulos.bind("<Configure>", lambda evento: descricao.configure(wraplength=max(140, evento.width)))

        rodape = tk.Frame(moldura, bg=BRANCO, highlightthickness=1, highlightbackground=LINHA, padx=10, pady=8)
        rodape.pack(side="bottom", fill="x", pady=(12, 0))
        estado = tk.StringVar(moldura, value="Use um exemplo fictício para testar este módulo.")
        principal = ttk.Button(rodape, text=modulo.acao, style="Acao.TButton", command=lambda: self.executar(chave))
        principal.pack(side="right", padx=(12, 0))
        rodape_texto = tk.Frame(rodape, bg=BRANCO)
        rodape_texto.pack(side="left", fill="x", expand=True, padx=(5, 0))
        estado_label = tk.Label(rodape_texto, textvariable=estado, bg=BRANCO, fg=SUAVE, font=(FONTE, 10),
                                anchor="w", justify="left", padx=0, pady=0)
        estado_label.pack(fill="x")
        rodape_texto.bind("<Configure>", lambda evento: estado_label.configure(wraplength=max(100, evento.width)))

        grade = tk.Frame(moldura, bg=FUNDO)
        grade.pack(fill="both", expand=True)
        grade.grid_rowconfigure(0, weight=1)
        grade.grid_columnconfigure((0, 1), weight=1, uniform="coluna")
        esquerda = tk.Frame(grade, bg=BRANCO, highlightbackground=LINHA, highlightthickness=1, padx=13, pady=12)
        direita = tk.Frame(grade, bg=BRANCO, highlightbackground=LINHA, highlightthickness=1, padx=13, pady=12)
        esquerda.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        direita.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        for coluna, rotulo in ((esquerda, modulo.entrada), (direita, modulo.saida)):
            tk.Label(coluna, text=rotulo, bg=BRANCO, fg=TEXTO, font=(FONTE, 12, "bold"), padx=0, pady=0,
                     anchor="w").pack(fill="x", pady=(0, 8))

        barra_esq = tk.Frame(esquerda, bg=BRANCO)
        barra_dir = tk.Frame(direita, bg=BRANCO)
        barra_esq.pack(side="top", fill="x", pady=(0, 9))
        barra_dir.pack(side="top", fill="x", pady=(0, 9))
        barra_esq.pack_propagate(False)
        barra_dir.pack_propagate(False)
        acoes = [principal]

        if chave in {"contrato", "processo"}:
            acoes.append(self._botao(barra_esq, "Importar", lambda: self.importar(chave)))
        if chave == "peca":
            tipos = ttk.Combobox(barra_esq, values=TIPOS, textvariable=self.tipo_peca, width=13, state="readonly",
                                  font=(FONTE, 10))
            tipos.pack(side="left", padx=(0, 6))
            acoes.append(tipos)
            acoes.extend([self._botao(barra_dir, "Abrir", lambda: self.importar("peca", minuta=True)),
                          self._botao(barra_dir, "Revisar com IA", self.revisar),
                          self._botao(barra_dir, "Salvar", self.salvar)])
        else:
            dica = "Resumos e links do Planalto" if chave == "pesquisa" else "Referências por página ou linha"
            tk.Label(barra_dir, text=dica, bg=BRANCO, fg=SUAVE, font=(FONTE, 9), anchor="w", padx=0).pack(side="left")

        acoes.append(self._botao(barra_esq, "Usar exemplo", lambda: self.carregar_exemplo(chave)))
        altura_barra = max(controle.winfo_reqheight() for barra in (barra_esq, barra_dir) for controle in barra.winfo_children())
        for barra in (barra_esq, barra_dir):
            barra.configure(height=altura_barra)
        entrada = AreaTexto(esquerda, dica=modulo.dica_entrada)
        entrada.pack(fill="both", expand=True)
        saida = AreaTexto(direita, editavel=chave == "peca", dica=modulo.dica_saida,
                          icone=icone if chave != "peca" else None)
        saida.pack(fill="both", expand=True)
        return Painel(moldura, entrada, saida, estado, acoes)

    def _botao(self, pai: tk.Misc, texto: str, comando: Callable) -> ttk.Button:
        botao = ttk.Button(pai, text=texto, command=comando, width=0)
        botao.pack(side="left", padx=(0, 5))
        return botao

    def mostrar(self, chave: str) -> None:
        if self.ativa == chave:
            return
        if self.ativa is not None:
            self.paginas[self.ativa].pack_forget()
            self.marcadores[self.ativa].place_forget()
            self.navegacao[self.ativa].configure(bg=ESCURA, fg=TEXTO_LATERAL, activebackground=MENU_HOVER,
                                                 image=self.imagens[f"{self.ativa}-menu"])
        self.ativa = chave
        self.paginas[chave].pack(fill="both", expand=True)
        self.navegacao[chave].configure(bg=MENU_ATIVO, fg=BRANCO, activebackground=MENU_ATIVO,
                                        image=self.imagens[f"{chave}-ativo"])
        self.marcadores[chave].place(x=1, y=5, relheight=1, height=-10)
        self.rotulo_inicio.pack_forget()
        self.voltar.pack_forget()
        if chave == "inicio":
            self.rotulo_inicio.pack(side="left")
        else:
            self.voltar.pack(side="left")

    def carregar_exemplo(self, chave: str) -> None:
        painel = self.paineis[chave]
        exemplo = MODULOS[chave].exemplo
        atual = painel.entrada.obter().strip()
        if atual and atual != exemplo and not self._confirmar("Substituir a entrada pelo exemplo fictício?"):
            return
        painel.entrada.escrever(exemplo)
        painel.documento = None
        painel.estado.set("Exemplo fictício carregado.")
        painel.entrada.campo.focus_set()

    def importar(self, chave: str, minuta: bool = False) -> None:
        painel = self.paineis[chave]
        destino = painel.saida if minuta else painel.entrada
        if destino.obter().strip() and not self._confirmar("Substituir o texto atual pelo arquivo importado?"):
            return
        nome = filedialog.askopenfilename(parent=self.janela, title="Abrir documento", filetypes=ARQUIVOS)
        if not nome:
            return
        caminho = Path(nome)

        def receber(documento: Documento) -> None:
            destino.escrever(documento.texto)
            if not minuta:
                painel.documento = documento
            estado = f"Arquivo importado: {caminho.name}"
            if documento.paginas_sem_texto:
                estado += f" · {len(documento.paginas_sem_texto)} página(s) sem texto selecionável."
            painel.estado.set(estado)

        self._trabalho(painel, lambda: abrir_documento(caminho), receber, "Lendo o arquivo…")

    def executar(self, chave: str) -> None:
        painel = self.paineis[chave]
        texto = painel.entrada.obter()
        assistente = self.assistente if self.permitir_ia.get() else None
        if chave == "peca":
            if painel.saida.obter().strip() and not self._confirmar("Substituir a minuta atual pela nova versão?"):
                return
            tipo = self.tipo_peca.get()
            tarefa = lambda: _redigir(tipo, texto, assistente)
        elif chave == "pesquisa":
            tarefa = lambda: _pesquisar(texto, assistente)
        else:
            original = painel.documento
            documento = original if original and original.texto == texto else Documento((texto,))
            tarefa = lambda: _analisar(chave, documento, assistente)

        def receber(resultado: tuple) -> None:
            conteudo, estado = resultado
            if chave == "peca":
                painel.saida.escrever(conteudo)
                painel.saida.campo.focus_set()
            else:
                painel.saida.mostrar(conteudo)
            painel.estado.set(estado)

        progresso = "Processando a solicitação com IA…" if assistente else "Processando localmente…"
        self._trabalho(painel, tarefa, receber, progresso)

    def revisar(self) -> None:
        painel = self.paineis["peca"]
        minuta = painel.saida.obter()
        if not minuta.strip():
            painel.estado.set("Escreva, abra ou gere uma minuta para revisar.")
            return
        if not self.permitir_ia.get():
            painel.estado.set("Ative a IA pela OpenAI para pedir uma revisão automática.")
            return
        pedido = simpledialog.askstring("Revisar minuta", "O que você quer ajustar? Ex.: simplificar o parágrafo dos fatos.",
                                         parent=self.janela)
        if not pedido or not pedido.strip():
            return

        def receber(proposta: str) -> None:
            dialogo = tk.Toplevel(self.janela, bg=FUNDO)
            dialogo.title("Proposta de revisão")
            dialogo.geometry("760x590")
            dialogo.minsize(540, 410)
            dialogo.transient(self.janela)
            tk.Label(dialogo, text="Proposta de revisão", bg=FUNDO, fg=TEXTO, font=(SERIFA, 22), padx=0).pack(
                anchor="w", padx=22, pady=(16, 3))
            tk.Label(dialogo, text="Confira a sugestão antes de aplicar as alterações.", bg=FUNDO, fg=SUAVE,
                     font=(FONTE, 10), padx=0).pack(anchor="w", padx=22, pady=(0, 13))
            previa = AreaTexto(dialogo, editavel=False)
            previa.pack(expand=True, fill="both", padx=22)
            previa.escrever(proposta)
            botoes = tk.Frame(dialogo, bg=FUNDO)
            botoes.pack(anchor="e", padx=22, pady=14)

            def aplicar() -> None:
                painel.saida.escrever(proposta)
                painel.estado.set("Revisão aplicada à minuta.")
                dialogo.destroy()

            self._botao(botoes, "Fechar proposta", dialogo.destroy)
            ttk.Button(botoes, text="Aplicar revisão", style="Acao.TButton", command=aplicar).pack(side="left", padx=(4, 0))
            dialogo.bind("<Escape>", lambda evento: dialogo.destroy())
            dialogo.grab_set()
            dialogo.focus_set()
            painel.estado.set("Proposta de revisão pronta para conferência.")

        self._trabalho(painel, lambda: self.assistente.revisar(minuta, pedido), receber, "Preparando a proposta de revisão…")

    def salvar(self) -> None:
        painel = self.paineis["peca"]
        texto = painel.saida.obter()
        if not texto.strip():
            painel.estado.set("Escreva ou gere uma minuta para salvar.")
            return
        nome = filedialog.asksaveasfilename(parent=self.janela, title="Salvar minuta", initialfile="minuta.txt",
                                            defaultextension=".txt", filetypes=[("Texto", "*.txt"), ("Word", "*.docx")])
        if nome:
            caminho = Path(nome)
            self._trabalho(painel, lambda: salvar_peca(caminho, texto),
                           lambda _: painel.estado.set(f"Minuta salva em {caminho.name}."), "Salvando minuta…")

    def _confirmar(self, mensagem: str) -> bool:
        return messagebox.askyesno("Confirmar substituição", mensagem, parent=self.janela)

    def _trabalho(self, painel: Painel, tarefa: Callable, receber: Callable, progresso: str) -> None:
        if self.ocupado:
            painel.estado.set("Aguarde a operação em andamento.")
            return
        self.ocupado = True
        painel.estado.set(progresso)
        painel.entrada.bloquear(True)
        painel.saida.bloquear(True)
        for botao in painel.acoes:
            botao.state(["disabled"])
        respostas = Queue()

        def rodar() -> None:
            try:
                respostas.put((True, tarefa()))
            except (ValueError, FalhaIA) as erro:
                respostas.put((False, str(erro)))
            except Exception:
                respostas.put((False, "A operação falhou. Confira o arquivo ou a pasta de destino e tente novamente."))

        def conferir() -> None:
            try:
                sucesso, resultado = respostas.get_nowait()
            except Empty:
                self.janela.after(40, conferir)
                return
            self.ocupado = False
            for botao in painel.acoes:
                botao.state(["!disabled"])
            painel.entrada.bloquear(False)
            painel.saida.bloquear(False)
            if sucesso:
                receber(resultado)
            else:
                painel.estado.set(resultado)

        Thread(target=rodar, daemon=True).start()
        self.janela.after(40, conferir)

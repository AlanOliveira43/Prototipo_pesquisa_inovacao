from pathlib import Path
import tkinter as tk
from tkinter import ttk


FUNDO = "#F5F3EE"
BRANCO = "#FFFFFF"
CAMPO = "#FAFBF9"
TEXTO = "#172E34"
SUAVE = "#52666B"
LINHA = "#DCE3DE"
ESCURA = "#11272E"
FAIXA = "#142D35"
DESTAQUE = "#245C50"
OURO = "#E7BE80"
TEXTO_LATERAL = "#C2D2D3"
MENU_ATIVO = "#263E43"
MENU_HOVER = "#1B353C"
FONTE = "Segoe UI"
SERIFA = "Georgia"


class Imagens:
    def __init__(self, janela: tk.Tk):
        self.janela = janela
        self.imagens: dict[str, tk.PhotoImage] = {}

    def __getitem__(self, nome: str) -> tk.PhotoImage:
        if nome not in self.imagens:
            self.imagens[nome] = self._carregar(nome)
        return self.imagens[nome]

    def _carregar(self, nome: str) -> tk.PhotoImage:
        caminho = Path(__file__).with_name("assets") / f"{nome}.png"
        try:
            return tk.PhotoImage(master=self.janela, data=caminho.read_bytes(), format="png")
        except (OSError, tk.TclError):
            from .imagens_embutidas import PNG

            return tk.PhotoImage(master=self.janela, data=PNG[nome], format="png")


def aplicar_tema(janela: tk.Tk) -> None:
    estilo = ttk.Style(janela)
    estilo.theme_use("clam")
    estilo.configure("TButton", font=(FONTE, 10, "bold"), padding=(8, 7), background=BRANCO, foreground=TEXTO,
                     bordercolor=LINHA, lightcolor=BRANCO, darkcolor=BRANCO, focuscolor=DESTAQUE, focusthickness=1)
    estilo.map("TButton", background=[("pressed", "#E5EEE8"), ("active", "#F3F7F4")],
               bordercolor=[("focus", DESTAQUE), ("active", "#AFC5B9")],
               foreground=[("disabled", "#6C7E79")])
    estilo.configure("Acao.TButton", padding=(18, 10), font=(FONTE, 10, "bold"),
                     background=DESTAQUE, foreground=BRANCO, bordercolor=DESTAQUE,
                     lightcolor=DESTAQUE, darkcolor=DESTAQUE, focuscolor=BRANCO)
    estilo.map("Acao.TButton", background=[("disabled", "#E0E9E2"), ("pressed", "#173B35"), ("active", "#1D4D42")],
               bordercolor=[("focus", "#143A33"), ("disabled", "#E0E9E2"), ("active", "#1D4D42")],
               foreground=[("disabled", "#53665B")])
    estilo.configure("Vertical.TScrollbar", background="#D7E2DB", troughcolor=CAMPO, arrowcolor=SUAVE,
                     bordercolor=CAMPO, lightcolor="#D7E2DB", darkcolor="#D7E2DB", arrowsize=10, gripcount=0)
    estilo.map("Vertical.TScrollbar", background=[("active", "#B9CDC2")])
    estilo.configure("TCombobox", padding=(7, 5), bordercolor=LINHA, arrowcolor=DESTAQUE)
    estilo.map("TCombobox", fieldbackground=[("readonly", BRANCO)], foreground=[("readonly", TEXTO)])
    janela.option_add("*TCombobox*Listbox.font", (FONTE, 10))

"""Termômetro do PC — Interface super simples para ver temperatura da GPU e CPU."""

from __future__ import annotations

import ctypes
import platform
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from typing import Optional

from sensors import ComponentReading, get_cpu_name, read_cpu, read_gpu


# Habilita nitidez em monitores de alta resolução (HiDPI) no Windows.
if platform.system() == "Windows":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


# Paleta clara, suave e com excelente contraste para qualquer idade.
COLORS = {
    "bg": "#F2F6FA",
    "card": "#FFFFFF",
    "border": "#DCE4EE",
    "text": "#1B2A3B",
    "muted": "#5C6E82",
    "track": "#E6ECF3",
    "green": "#189A5B",
    "green_bg": "#E5F6ED",
    "yellow": "#D98A00",
    "yellow_bg": "#FFF5DF",
    "red": "#D63A3A",
    "red_bg": "#FDECEC",
    "gray": "#8796A7",
    "gray_bg": "#EEF2F6",
    "primary": "#246BCE",
    "primary_hover": "#1C56A8",
    "secondary_bg": "#E9EFF6",
    "secondary_hover": "#D9E4F0",
}

FONT_FAMILY = "Segoe UI" if platform.system() == "Windows" else "Helvetica"
REFRESH_MS = 2000


def classify_temp(temp_c: Optional[float]) -> tuple[str, str, str, str, str]:
    """Retorna (rótulo, mensagem_curta, cor, cor_fundo, nível)."""
    if temp_c is None:
        return (
            "Indisponível",
            "Sensor não detectado no Windows.",
            COLORS["gray"],
            COLORS["gray_bg"],
            "none",
        )
    if temp_c <= 60:
        return (
            "Tudo ótimo",
            "Temperatura fresca e segura.",
            COLORS["green"],
            COLORS["green_bg"],
            "ok",
        )
    if temp_c <= 79:
        return (
            "Morno",
            "Normal em jogos ou uso pesado.",
            COLORS["yellow"],
            COLORS["yellow_bg"],
            "warm",
        )
    return (
        "Quente!",
        "Atenção: deixe o PC esfriar um pouco.",
        COLORS["red"],
        COLORS["red_bg"],
        "hot",
    )


def describe_usage(usage_pct: Optional[float]) -> str:
    if usage_pct is None:
        return "Sem informação"
    if usage_pct < 20:
        return "Descansando"
    if usage_pct < 60:
        return "Uso normal"
    return "Trabalhando bastante"


class SensorCard(tk.Frame):
    """Cartão visual grande e claro para mostrar um componente (GPU ou CPU)."""

    def __init__(
        self,
        master: tk.Widget,
        title: str,
        icon: str,
        on_help_sensor=None,
    ) -> None:
        super().__init__(
            master,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=26,
            pady=22,
        )
        self.on_help_sensor = on_help_sensor

        # Cabeçalho
        header = tk.Frame(self, bg=COLORS["card"])
        header.pack(fill="x")

        tk.Label(
            header,
            text=f"{icon}  {title}",
            font=(FONT_FAMILY, 16, "bold"),
            fg=COLORS["text"],
            bg=COLORS["card"],
            anchor="w",
        ).pack(side="left")

        self.badge = tk.Label(
            header,
            text="● Lendo...",
            font=(FONT_FAMILY, 10, "bold"),
            fg=COLORS["gray"],
            bg=COLORS["gray_bg"],
            padx=12,
            pady=4,
        )
        self.badge.pack(side="right")

        # Nome do modelo (discreto)
        self.model_label = tk.Label(
            self,
            text="Detectando modelo...",
            font=(FONT_FAMILY, 10),
            fg=COLORS["muted"],
            bg=COLORS["card"],
            anchor="w",
        )
        self.model_label.pack(fill="x", pady=(4, 14))

        # Mostrador circular (gauge)
        self.gauge = tk.Canvas(
            self,
            width=250,
            height=195,
            bg=COLORS["card"],
            highlightthickness=0,
        )
        self.gauge.pack(pady=(0, 6))

        # Mensagem amigável de status
        self.message_label = tk.Label(
            self,
            text="Aguardando primeira leitura...",
            font=(FONT_FAMILY, 11, "bold"),
            fg=COLORS["muted"],
            bg=COLORS["card"],
            wraplength=310,
            justify="center",
        )
        self.message_label.pack(pady=(0, 12))

        # Botão opcional "Como ativar?" (mostrado apenas quando não há sensor)
        self.help_btn = tk.Button(
            self,
            text="Como ver a temperatura?",
            font=(FONT_FAMILY, 10, "bold"),
            fg=COLORS["primary"],
            bg=COLORS["secondary_bg"],
            activebackground=COLORS["secondary_hover"],
            activeforeground=COLORS["primary_hover"],
            relief="flat",
            cursor="hand2",
            padx=14,
            pady=6,
            command=self._handle_help,
        )

        # Separador sutil
        self.sep = tk.Frame(self, bg=COLORS["track"], height=1)
        self.sep.pack(fill="x", pady=(10, 12))

        # Barra de esforço (uso atual)
        usage_top = tk.Frame(self, bg=COLORS["card"])
        usage_top.pack(fill="x")

        tk.Label(
            usage_top,
            text="Esforço agora",
            font=(FONT_FAMILY, 10, "bold"),
            fg=COLORS["text"],
            bg=COLORS["card"],
        ).pack(side="left")

        self.usage_value = tk.Label(
            usage_top,
            text="--%",
            font=(FONT_FAMILY, 10, "bold"),
            fg=COLORS["muted"],
            bg=COLORS["card"],
        )
        self.usage_value.pack(side="right")

        self.usage_bar = tk.Canvas(
            self,
            height=12,
            bg=COLORS["track"],
            highlightthickness=0,
        )
        self.usage_bar.pack(fill="x", pady=(6, 4))
        self.usage_bar.bind("<Configure>", lambda _e: self._draw_usage_bar())

        self.usage_desc = tk.Label(
            self,
            text="",
            font=(FONT_FAMILY, 9),
            fg=COLORS["muted"],
            bg=COLORS["card"],
            anchor="w",
        )
        self.usage_desc.pack(fill="x")

        # Informação extra (ex.: ventoinha da GPU)
        self.extra_label = tk.Label(
            self,
            text="",
            font=(FONT_FAMILY, 9),
            fg=COLORS["muted"],
            bg=COLORS["card"],
            anchor="w",
        )
        self.extra_label.pack(fill="x", pady=(6, 0))

        self._last_usage: Optional[float] = None
        self._last_color: str = COLORS["gray"]
        self._draw_gauge(None, COLORS["gray"])

    def _handle_help(self) -> None:
        if self.on_help_sensor:
            self.on_help_sensor()

    def _draw_gauge(self, temp_c: Optional[float], color: str) -> None:
        c = self.gauge
        c.delete("all")

        # Caixa do arco (círculo centralizado)
        cx, cy, r = 125, 118, 86
        bbox = (cx - r, cy - r, cx + r, cy + r)
        start_angle = 215
        total_extent = -250  # sentido horário

        # Fundo do arco
        c.create_arc(
            bbox,
            start=start_angle,
            extent=total_extent,
            style="arc",
            outline=COLORS["track"],
            width=20,
        )

        # Arco preenchido conforme temperatura (escala de 20°C a 100°C)
        if temp_c is not None:
            ratio = max(0.03, min(1.0, (temp_c - 20.0) / 80.0))
            c.create_arc(
                bbox,
                start=start_angle,
                extent=total_extent * ratio,
                style="arc",
                outline=color,
                width=20,
            )
            value_text = f"{round(temp_c)}°C"
            value_color = COLORS["text"]
            sub_text = "temperatura agora"
        else:
            value_text = "—"
            value_color = COLORS["gray"]
            sub_text = "sensor indisponível"

        c.create_text(
            cx,
            cy - 8,
            text=value_text,
            font=(FONT_FAMILY, 38, "bold"),
            fill=value_color,
        )
        c.create_text(
            cx,
            cy + 30,
            text=sub_text,
            font=(FONT_FAMILY, 10),
            fill=COLORS["muted"],
        )

        # Rótulos simples de escala
        c.create_text(
            cx - 72,
            cy + 68,
            text="Frio",
            font=(FONT_FAMILY, 9),
            fill=COLORS["muted"],
        )
        c.create_text(
            cx + 72,
            cy + 68,
            text="Quente",
            font=(FONT_FAMILY, 9),
            fill=COLORS["muted"],
        )

    def _draw_usage_bar(self) -> None:
        bar = self.usage_bar
        bar.delete("all")
        width = max(1, bar.winfo_width())
        height = max(1, bar.winfo_height())
        if self._last_usage is None:
            return
        pct = max(0.0, min(100.0, self._last_usage))
        fill_w = width * (pct / 100.0)
        if fill_w > 0:
            bar.create_rectangle(0, 0, fill_w, height, fill=self._last_color, width=0)

    def update_reading(self, reading: ComponentReading) -> str:
        """Atualiza o cartão e retorna o nível ('ok', 'warm', 'hot', 'none')."""
        self.model_label.config(text=reading.name)

        label, msg, color, bg_color, level = classify_temp(reading.temp_c)
        self.badge.config(text=f"● {label}", fg=color, bg=bg_color)
        self._draw_gauge(reading.temp_c, color)

        if reading.temp_c is None and reading.note:
            self.message_label.config(text=reading.note, fg=COLORS["muted"])
            if self.on_help_sensor:
                self.help_btn.pack(before=self.sep, pady=(0, 6))
        else:
            self.message_label.config(text=msg, fg=color)
            self.help_btn.pack_forget()

        # Uso atual
        self._last_usage = reading.usage_pct
        self._last_color = color if reading.temp_c is not None else COLORS["primary"]
        if reading.usage_pct is not None:
            self.usage_value.config(text=f"{round(reading.usage_pct)}%")
            self.usage_desc.config(text=describe_usage(reading.usage_pct))
        else:
            self.usage_value.config(text="--%")
            self.usage_desc.config(text="Sem informação de esforço")
        self._draw_usage_bar()

        # Ventoinha (quando disponível)
        if reading.fan_pct is not None:
            if reading.fan_pct == 0:
                self.extra_label.config(text="Ventoinha: parada (PC bem fresco)")
            else:
                self.extra_label.config(text=f"Ventoinha: {round(reading.fan_pct)}% da força")
        elif reading.source:
            self.extra_label.config(text=f"Leitura via: {reading.source}")
        else:
            self.extra_label.config(text=" ")

        return level


class TermometroApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Termômetro do PC")
        self.root.configure(bg=COLORS["bg"])
        self.root.minsize(780, 610)
        self.root.geometry("840x640")

        # Centraliza a janela na tela
        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth() - 840) // 2
        y = max(20, (self.root.winfo_screenheight() - 640) // 2)
        self.root.geometry(f"840x640+{x}+{y}")

        self.auto_refresh = True
        self.is_reading = False
        self._after_id: Optional[str] = None
        self.cpu_name = "Processador"
        self.gpu_name = "Placa de Vídeo"

        self._build_ui()
        self._load_initial_names_and_start()

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, bg=COLORS["bg"], padx=28, pady=22)
        container.pack(fill="both", expand=True)

        # Topo
        header = tk.Frame(container, bg=COLORS["bg"])
        header.pack(fill="x", pady=(0, 18))

        title_box = tk.Frame(header, bg=COLORS["bg"])
        title_box.pack(side="left", fill="x", expand=True)

        tk.Label(
            title_box,
            text="🌡️ Termômetro do PC",
            font=(FONT_FAMILY, 24, "bold"),
            fg=COLORS["text"],
            bg=COLORS["bg"],
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            title_box,
            text="Veja de forma fácil se o seu computador está fresco ou quente.",
            font=(FONT_FAMILY, 11),
            fg=COLORS["muted"],
            bg=COLORS["bg"],
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        self.time_label = tk.Label(
            header,
            text="Atualizando...",
            font=(FONT_FAMILY, 10),
            fg=COLORS["muted"],
            bg=COLORS["bg"],
        )
        self.time_label.pack(side="right", anchor="n", pady=(10, 0))

        # Grade com os 2 cartões lado a lado
        cards = tk.Frame(container, bg=COLORS["bg"])
        cards.pack(fill="both", expand=True)
        cards.columnconfigure(0, weight=1, uniform="card")
        cards.columnconfigure(1, weight=1, uniform="card")

        self.gpu_card = SensorCard(
            cards,
            title="Placa de Vídeo",
            icon="🎮",
        )
        self.gpu_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.cpu_card = SensorCard(
            cards,
            title="Processador",
            icon="🧠",
            on_help_sensor=self.show_cpu_help_dialog,
        )
        self.cpu_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        # Faixa de resumo geral
        self.summary_frame = tk.Frame(
            container,
            bg=COLORS["gray_bg"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=18,
            pady=12,
        )
        self.summary_frame.pack(fill="x", pady=(18, 16))

        self.summary_label = tk.Label(
            self.summary_frame,
            text="Verificando as temperaturas do seu computador...",
            font=(FONT_FAMILY, 11, "bold"),
            fg=COLORS["text"],
            bg=COLORS["gray_bg"],
            anchor="w",
        )
        self.summary_label.pack(fill="x")

        # Botões grandes e fáceis de clicar
        actions = tk.Frame(container, bg=COLORS["bg"])
        actions.pack(fill="x")

        self.refresh_btn = tk.Button(
            actions,
            text="🔄  Atualizar agora",
            font=(FONT_FAMILY, 11, "bold"),
            fg="#FFFFFF",
            bg=COLORS["primary"],
            activebackground=COLORS["primary_hover"],
            activeforeground="#FFFFFF",
            relief="flat",
            cursor="hand2",
            padx=20,
            pady=10,
            command=self.trigger_refresh,
        )
        self.refresh_btn.pack(side="left")

        self.pause_btn = tk.Button(
            actions,
            text="⏸  Pausar",
            font=(FONT_FAMILY, 11, "bold"),
            fg=COLORS["text"],
            bg=COLORS["secondary_bg"],
            activebackground=COLORS["secondary_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            cursor="hand2",
            padx=20,
            pady=10,
            command=self.toggle_auto_refresh,
        )
        self.pause_btn.pack(side="left", padx=(12, 0))

        help_btn = tk.Button(
            actions,
            text="❓  O que significam as cores?",
            font=(FONT_FAMILY, 11, "bold"),
            fg=COLORS["text"],
            bg=COLORS["secondary_bg"],
            activebackground=COLORS["secondary_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=10,
            command=self.show_color_guide,
        )
        help_btn.pack(side="right")

    def _load_initial_names_and_start(self) -> None:
        def worker() -> None:
            name = get_cpu_name()
            self.cpu_name = name
            self.root.after(0, self.trigger_refresh)

        threading.Thread(target=worker, daemon=True).start()

    def trigger_refresh(self) -> None:
        if self.is_reading:
            return
        self.is_reading = True
        self.refresh_btn.config(text="⏳  Lendo...")

        def worker() -> None:
            gpu = read_gpu(self.gpu_name)
            cpu = read_cpu(self.cpu_name)
            if gpu.name:
                self.gpu_name = gpu.name
            self.root.after(0, lambda: self._apply_readings(gpu, cpu))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_readings(self, gpu: ComponentReading, cpu: ComponentReading) -> None:
        self.is_reading = False
        self.refresh_btn.config(text="🔄  Atualizar agora")

        gpu_level = self.gpu_card.update_reading(gpu)
        cpu_level = self.cpu_card.update_reading(cpu)

        now_str = datetime.now().strftime("%H:%M:%S")
        self.time_label.config(text=f"Última leitura: {now_str}")

        self._update_summary(gpu_level, cpu_level)

        if self._after_id:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        if self.auto_refresh:
            self._after_id = self.root.after(REFRESH_MS, self.trigger_refresh)

    def _update_summary(self, gpu_level: str, cpu_level: str) -> None:
        levels = {gpu_level, cpu_level}
        if "hot" in levels:
            bg, fg = COLORS["red_bg"], COLORS["red"]
            text = "🔴 Atenção: uma das peças está bem quente. Feche programas pesados ou confira a ventilação."
        elif "warm" in levels:
            bg, fg = COLORS["yellow_bg"], COLORS["yellow"]
            text = "🟡 Tudo normal! Seu computador está morno (comum em jogos ou vídeos pesados)."
        elif "ok" in levels and "none" in levels:
            bg, fg = COLORS["green_bg"], COLORS["green"]
            text = "✅ A placa de vídeo está fresca e funcionando muito bem. (Temperatura do processador sem leitura.)"
        elif "ok" in levels:
            bg, fg = COLORS["green_bg"], COLORS["green"]
            text = "✅ Tudo ótimo! Seu computador está fresco e seguro para usar."
        else:
            bg, fg = COLORS["gray_bg"], COLORS["text"]
            text = "ℹ️ Nenhum sensor de temperatura pôde ser lido agora. Clique em 'Como ver a temperatura?' no processador."

        self.summary_frame.config(bg=bg)
        self.summary_label.config(text=text, bg=bg, fg=fg)

    def toggle_auto_refresh(self) -> None:
        self.auto_refresh = not self.auto_refresh
        if self.auto_refresh:
            self.pause_btn.config(text="⏸  Pausar")
            self.trigger_refresh()
        else:
            self.pause_btn.config(text="▶  Continuar")
            if self._after_id:
                self.root.after_cancel(self._after_id)
                self._after_id = None

    def show_color_guide(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("O que significam as cores?")
        win.configure(bg=COLORS["bg"])
        win.geometry("480x400")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        box = tk.Frame(win, bg=COLORS["bg"], padx=26, pady=22)
        box.pack(fill="both", expand=True)

        tk.Label(
            box,
            text="Guia rápido das temperaturas",
            font=(FONT_FAMILY, 16, "bold"),
            fg=COLORS["text"],
            bg=COLORS["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        items = [
            (
                "🟢  Verde — até 60°C (Tudo ótimo)",
                "Seu computador está fresco e saudável. Pode usar tranquilamente.",
                COLORS["green_bg"],
                COLORS["green"],
            ),
            (
                "🟡  Amarelo — de 61°C a 79°C (Morno)",
                "Normal quando você está jogando, editando vídeos ou usando programas pesados.",
                COLORS["yellow_bg"],
                COLORS["yellow"],
            ),
            (
                "🔴  Vermelho — 80°C ou mais (Quente!)",
                "Está bem quente. Evite tampar as saídas de ar e dê um descanso para o PC.",
                COLORS["red_bg"],
                COLORS["red"],
            ),
        ]

        for heading, desc, bg, fg in items:
            card = tk.Frame(box, bg=bg, padx=14, pady=10)
            card.pack(fill="x", pady=(0, 10))
            tk.Label(
                card,
                text=heading,
                font=(FONT_FAMILY, 11, "bold"),
                fg=fg,
                bg=bg,
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                card,
                text=desc,
                font=(FONT_FAMILY, 10),
                fg=COLORS["text"],
                bg=bg,
                anchor="w",
                wraplength=390,
                justify="left",
            ).pack(fill="x", pady=(2, 0))

        tk.Button(
            box,
            text="Entendi!",
            font=(FONT_FAMILY, 11, "bold"),
            fg="#FFFFFF",
            bg=COLORS["primary"],
            activebackground=COLORS["primary_hover"],
            activeforeground="#FFFFFF",
            relief="flat",
            cursor="hand2",
            padx=26,
            pady=8,
            command=win.destroy,
        ).pack(pady=(12, 0))

    def show_cpu_help_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Como ver a temperatura do processador?")
        win.configure(bg=COLORS["bg"])
        win.geometry("510x385")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        box = tk.Frame(win, bg=COLORS["bg"], padx=26, pady=22)
        box.pack(fill="both", expand=True)

        tk.Label(
            box,
            text="Por que a temperatura não apareceu?",
            font=(FONT_FAMILY, 15, "bold"),
            fg=COLORS["text"],
            bg=COLORS["bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        tk.Label(
            box,
            text=(
                "O Windows não mostra a temperatura do processador sozinho por "
                "motivos de segurança. Para liberar essa leitura aqui no Termômetro do PC, "
                "basta usar o programa gratuito LibreHardwareMonitor:"
            ),
            font=(FONT_FAMILY, 10),
            fg=COLORS["muted"],
            bg=COLORS["bg"],
            wraplength=455,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        steps = (
            "1. Clique no botão abaixo para abrir a página oficial.\n\n"
            "2. Baixe a versão mais recente (.zip) e extraia em uma pasta.\n\n"
            "3. Abra o LibreHardwareMonitor.exe e deixe ele aberto (pode minimizar).\n\n"
            "4. Volte aqui: os graus do processador vão aparecer automaticamente!"
        )
        card = tk.Frame(box, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1, padx=16, pady=14)
        card.pack(fill="x", pady=(0, 16))

        tk.Label(
            card,
            text=steps,
            font=(FONT_FAMILY, 10),
            fg=COLORS["text"],
            bg=COLORS["card"],
            justify="left",
            anchor="w",
        ).pack(fill="x")

        btns = tk.Frame(box, bg=COLORS["bg"])
        btns.pack(fill="x")

        tk.Button(
            btns,
            text="Abrir site oficial",
            font=(FONT_FAMILY, 10, "bold"),
            fg="#FFFFFF",
            bg=COLORS["primary"],
            activebackground=COLORS["primary_hover"],
            activeforeground="#FFFFFF",
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=8,
            command=lambda: webbrowser.open(
                "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases"
            ),
        ).pack(side="left")

        tk.Button(
            btns,
            text="Fechar",
            font=(FONT_FAMILY, 10, "bold"),
            fg=COLORS["text"],
            bg=COLORS["secondary_bg"],
            activebackground=COLORS["secondary_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=8,
            command=win.destroy,
        ).pack(side="right")


def main() -> None:
    root = tk.Tk()
    TermometroApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

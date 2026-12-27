# 🌡️ Termômetro do PC

Um programa simples e super intuitivo para verificar a temperatura da **Placa de Vídeo (GPU)** e do **Processador (CPU)** no Windows — **sem precisar abrir o LibreHardwareMonitor**.

## Como abrir

Basta dar **dois cliques** no arquivo **`Iniciar Termometro.bat`** (ele pede permissão de Administrador automaticamente para ler o sensor real da CPU AMD).

## O que significam as cores?

- 🟢 **Verde (até 60°C)**: Tudo ótimo! Temperatura fresca e segura.
- 🟡 **Amarelo (61°C a 79°C)**: Morno — normal em jogos ou programas pesados.
- 🔴 **Vermelho (80°C ou mais)**: Quente! Vale conferir a ventilação ou fechar programas pesados.

## Como funciona a leitura

- **Placa de Vídeo (NVIDIA)**: lida via `nvidia-smi`.
- **Processador (AMD Ryzen)**: lido diretamente via **AMD Ryzen Master SDK** (`AMDRyzenMasterCLI.exe`), já instalado no sistema — sem precisar do LibreHardwareMonitor aberto.
- Em computadores sem o SDK da AMD, o programa ainda tenta automaticamente **LibreHardwareMonitor**, **OpenHardwareMonitor** e **Windows ACPI** como alternativas.

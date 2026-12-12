# Linux Hardware Q&A Assistant

A local command-line assistant that answers natural-language questions about a Linux laptop using real, read-only system information. It supports an offline built-in answer mode and optional local LLM responses through Ollama.

## Features

- RAM: OS-visible total and currently available memory; DIMM slots, modules and firmware-reported maximum capacity when accessible.
- CPU: processor model, architecture, cores and threads.
- Storage: physical block devices, approximate capacity, SSD/HDD classification where Linux reports rotational status.
- GPU: graphics controllers detected by `lspci`.
- Motherboard: DMI board vendor/model/version when exposed by sysfs.
- Follow-up questions in one interactive session.
- No cloud API or external service is required.
- Optional local Ollama model for natural-language responses.

## Requirements

- Linux laptop (Ubuntu, Debian, Fedora, Mint, etc.).
- Python 3.10 or newer.
- Optional utilities: `lscpu`, `lsblk`, `lspci`, `dmidecode`.
- Optional Ollama installation for LLM mode.

The application handles missing utilities and inaccessible information gracefully.

## Run (offline mode)

```bash
git clone <your-repository-url>
cd linux-hardware-qa-assistant
python3 main.py
```

No Python packages need to be installed.

Example questions:
- How much RAM do I have?
- Can I add more RAM, and how much?
- What CPU is installed?
- Is my storage an SSD or HDD?
- Which GPU does my laptop have?
- What motherboard do I have?

Type `help` for examples and `exit` to quit.

## Optional: enable local LLM with Ollama

1. Install Ollama from https://ollama.com.
2. Download a local model:

```bash
ollama pull qwen2.5:3b
```

3. Start the assistant in LLM mode:

```bash
python3 main.py --ollama
```

Choose another installed model with `--model`, for example:

```bash
python3 main.py --ollama --model llama3.2:3b
```

Ollama runs locally. The assistant sends prompts and collected hardware tool results to the local Ollama service, not to a hosted AI API.

## Permissions and RAM upgrade information

Most information is available to a normal user. `dmidecode` may require root privileges to read firmware memory-device details. The application **never runs sudo and never escalates privileges**.

If you want to inspect DIMM slots and firmware-reported maximum capacity, you may start the application with:

```bash
sudo -E python3 main.py
```

Only do this if you understand the implications. The program still runs only its fixed, read-only inspection commands. If `sudo -E` is unavailable or your environment blocks it, simply run without it. Do not assume firmware-reported maximum capacity is the same as a guaranteed upgrade recommendation; confirm the laptop manufacturer's specifications before purchasing RAM.

## Architecture

```text
User question
    |
    v
CLI (hardware_assistant/cli.py)
    |
    v
Question router / optional Ollama tool-calling (assistant.py)
    |
    v
Allow-listed read-only tool registry (inspector.py)
    |
    +--> /proc/meminfo
    +--> lscpu
    +--> lsblk
    +--> lspci
    +--> dmidecode (optional; permission dependent)
    +--> /sys/class/dmi/id
    |
    v
Structured Python dictionaries
    |
    v
Grounded plain-language answer
```

### Security design

- Uses `subprocess.run()` with argument arrays and `shell=False` (the default).
- Only fixed executable names in the allow-list can be run.
- User input is never passed as a shell command or executable argument.
- Ollama tool calls are checked against the same registry; model-supplied arguments are ignored.
- Inspection operations are read-only.
- No automatic `sudo`, package installation, writes to system files, or network upload of hardware data.

### Accuracy and portability

- Missing commands or denied permissions produce unavailable fields instead of fabricated values.
- `/proc` and `/sys` are used where possible; command-line tools are optional.
- RAM maximum capacity and slot count are reported only when firmware information is readable.
- `lsblk` rotational metadata is used for SSD/HDD classification; unusual storage controllers may report incomplete metadata.

## Tests

Run:

```bash
python3 -m unittest discover -s tests -v
```

## Project structure

```text
linux-hardware-qa-assistant/
├── hardware_assistant/
│   ├── __init__.py
│   ├── assistant.py
│   ├── cli.py
│   └── inspector.py
├── tests/
│   └── test_assistant.py
├── main.py
└── README.md
```

## Suggested assessment demo

1. Run `python3 main.py`.
2. Ask `How much RAM do I have?`
3. Ask `Can I add more RAM, and how much?`
4. Ask `What CPU and GPU do I have?`
5. Ask `Is my storage an SSD or HDD?`
6. Demonstrate missing-permission handling by running as a normal user.
7. Explain that optional Ollama mode is local and that the model can call only the registered read-only tools.

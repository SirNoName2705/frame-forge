# Frame Forge installer flow

```mermaid
flowchart TD
    Start["Run install.sh in a desktop terminal"] --> Mode{"Desktop or Docker?"}
    Mode -->|Desktop| Camera
    Mode -->|Docker| Engine{"Docker installed and accessible?"}
    Engine -->|No| Stop["Show installation or access instructions and exit"]
    Engine -->|Yes| Camera{"Existing loopback device?"}
    Camera -->|Yes| Select["Reuse a device or ask which one to use"]
    Camera -->|No| Setup["Ask before installing a missing module or loading it at boot"]
    Select --> Permissions["Ask before granting access if needed"]
    Setup --> Permissions
    Permissions -->|Device readable and writable| Release["Resolve stable release"]
    Permissions -->|Declined or unavailable| EndSetup["Explain and exit"]
    Release -->|Desktop| Native["Choose application and data folders"]
    Native --> Install["Set up the locked Python environment"]
    Install --> Qt["Ask before installing missing Qt libraries"]
    Qt --> DesktopMenu["Install the menu entry"]
    DesktopMenu --> Models{"Supported GPU with missing models?"}
    Models -->|Yes| Want{"Download NVIDIA models now?"}
    Want -->|Yes| Key{"Enter NGC key"}
    Key -->|Provided| Tools["Check Docker and ask before installing gcc if missing"]
    Tools --> Download["Install RTX dependencies, download and verify models"]
    Models -->|No| Later
    Download --> Done
    Key -->|Empty| Later
    Want -->|No| Later
    Later["Optional models are available later in Models & Setup"] --> Done
    Release -->|Docker| Format{"Compose or docker run?"}
    Format -->|Compose| Folder["Check Compose and choose project folder"]
    Folder --> Data["Choose persistent data folder"]
    Format -->|docker run| Data
    Data --> Detect["Detect devices, permissions, display and available audio sockets"]
    Detect --> GPU{"Supported NVIDIA GPU?"}
    GPU -->|Yes| Enable{"Enable GPU access?"}
    Enable -->|Yes| SelectGPU["Ask which GPU to use if several are supported"]
    SelectGPU --> Access{"Selected GPU reachable in Docker?"}
    Access -->|Yes| Helper["Try to set up the Studio helper for later NGC key entry"]
    Access -->|No| Output
    Helper --> Output
    Enable -->|No| Output
    GPU -->|No| Output{"Selected Docker format?"}
    Output -->|Compose| Compose["Keep existing .env settings and ask before replacing a changed compose.yaml"]
    Compose --> ComposeCheck["Validate Compose config and test camera access"]
    ComposeCheck --> Save["Save Compose files and show docker compose up"]
    Output -->|docker run| RunCheck["Test camera access with docker run"]
    RunCheck --> Run["Print the standalone docker run command"]
    Save --> Menu["Install menu entry for the selected command"]
    Run --> Menu
    Menu --> Done["Open Frame Forge from the application menu"]
```

Folder prompts show the default. Press Enter to accept it. The installer asks before creating a missing folder.

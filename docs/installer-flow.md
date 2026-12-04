# Frame Forge installer flow

```mermaid
flowchart TD
    Start["Run install.sh in a desktop terminal"] --> Mode{"Desktop or Docker?"}
    Mode -->|Desktop| Camera
    Mode -->|Docker| Engine{"Docker installed and accessible?"}
    Engine -->|No| Stop["Show installation or access instructions and exit"]
    Engine -->|Yes| Camera{"Usable virtual camera?"}
    Camera -->|Yes| Release["Resolve stable release"]
    Camera -->|No| Setup["Offer missing module package, loading or device permissions as needed"]
    Setup -->|Approved and device accessible| Release
    Setup -->|Declined or unavailable| EndSetup["Explain and exit"]
    Release -->|Desktop| Native["Choose application and data folders"]
    Native --> Install["Install locked Python environment and menu entry"]
    Install --> Models{"Supported GPU with missing models?"}
    Models -->|Yes| Want{"Download NVIDIA models now?"}
    Want -->|Yes| Key{"Enter NGC key"}
    Key -->|Provided| Download["Download and verify"]
    Models -->|No| Done
    Download --> Done
    Key -->|Empty| Done
    Want -->|No| Done
    Release -->|Docker| Format{"Compose or docker run?"}
    Format -->|Compose| Folder["Check Compose and choose project folder"]
    Folder --> Data["Choose persistent data folder"]
    Format -->|docker run| Data
    Data --> Detect["Detect devices, permissions, display and available audio sockets"]
    Detect --> GPU{"Supported NVIDIA GPU?"}
    GPU -->|Yes| Enable{"Enable GPU access?"}
    Enable -->|Yes| Access{"Selected GPU reachable in Docker?"}
    Access -->|Yes| Helper["Configure the Studio helper if available; reuse existing models"]
    Access -->|No| Check
    Helper --> Check
    Enable -->|No| Check
    GPU -->|No| Check["Check device access with the selected configuration"]
    Check -->|Compose| Compose["Validate and save Compose files; show docker compose up"]
    Check -->|docker run| Run["Print the standalone docker run command"]
    Compose --> Menu["Install menu entry for the selected command"]
    Run --> Menu
    Menu --> Done["Open Frame Forge from the application menu"]
```

Folder prompts show the default. Press Enter to accept it. The installer asks before creating a missing folder or replacing a changed Compose file.

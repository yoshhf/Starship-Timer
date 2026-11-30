# Starship-Timer
[![Ask DeepWiki](https://devin.ai/assets/askdeepwiki.png)](https://deepwiki.com/yoshhf/Starship-Timer)

Starship-Timer is a sleek, minimalist focus timer designed to enhance productivity. It integrates seamlessly with [Obsidian](https://obsidian.md/) to automatically log your work and study sessions, helping you keep track of your progress without interrupting your workflow.

## Features

- **Multiple Timer Presets**: Includes Pomodoro, Deep Work, Long Focus, Flowtime, and custom duration settings.
- **Seamless Obsidian Integration**: Automatically appends completed sessions to your Obsidian Daily Note.
- **Flexible Log Formats**: Choose between a clean Markdown Table or Dataview inline fields for your logs.
- **Session History**: Review past sessions and view daily focus statistics directly within the app.
- **Focus Mode**: A minimal UI view that shows only the timer to reduce distractions.
- **Mini Player**: Close the main window and a compact timer widget stays on your screen for easy access.
- **Customizable Categories**: Organize your sessions with custom tags (e.g., `#coding`, `#research`).
- **Desktop Notifications**: Get notified when a focus or break session ends.
- **Modern UI**: A clean, dark-themed interface built with `customtkinter`.
- **Cross-Platform**: Packaged as a single executable for Windows, with support for running from source on macOS and Linux.

## Installation

### From Releases (Recommended)

You can download the latest pre-built executable for your operating system from the [Releases](https://github.com/yoshhf/Starship-Timer/releases) page.

### From Source (For Development)

If you prefer to run the application from the source code, you'll need Python 3 installed.

```bash
# 1. Clone the repository
git clone https://github.com/yoshhf/starship-timer.git
cd starship-timer

# 2. Create and activate a virtual environment (recommended)
python -m venv venv
# On macOS/Linux:
source venv/bin/activate
# On Windows:
venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the application
python main.py
```

## Configuration

All settings can be configured through the "Pengaturan" (Settings) view in the application.

### Obsidian Integration Setup

To enable automatic logging, you must configure the path to your Obsidian Daily Notes folder.

1.  Navigate to the **Settings** view.
2.  Under the **OBSIDIAN** section, click the "Browse" button next to "Daily Notes folder".
3.  Select the folder within your Obsidian vault where your daily notes are stored.
4.  Choose your preferred "Log Format":
    *   **Markdown Table**: Appends a new row to a table under a specified heading.
        ```markdown
        ## ⏱️ Log Belajar
        | Waktu | Topik / Tugas | Kategori | Durasi | Catatan |
        | :--- | :--- | :--- | :--- | :--- |
        | 08:00 - 08:25 | Belajar Python | #coding | 25 m | Mempelajari fungsi |
        ```
    *   **Dataview Inline**: Appends a task list item with Dataview-compatible inline fields.
        ```markdown
        - [x] 08:00 - 08:25 | [topik:: Belajar Python] | [kategori:: #coding] | [durasi:: 25] | Mempelajari fungsi
        ```

If the path is not configured, completed sessions will be saved locally and can be synced later from the "Riwayat" (History) view.

## Building the Executable

To build the executable from source, ensure you have installed the dependencies from `requirements.txt`, then run the build script:

```bash
python build.py
```

The final executable will be located in the `dist/` directory.

## Project Structure

The project is organized with a clear separation between core logic and the user interface.

-   `main.py`: The main application entry point.
-   `build.py`: A script to simplify building the executable with PyInstaller.
-   `src/`: Contains all core application source code.
    -   `config_manager.py`: Manages application settings and session history using a local SQLite database.
    -   `obsidian_sync.py`: Handles the logic for writing session logs to Obsidian daily notes.
    -   `session_manager.py`: Manages the lifecycle of a focus session (creation, completion, stats).
    -   `sound_manager.py`: Generates and plays the `chime.wav` sound for notifications.
    -   `timer_engine.py`: The core timer mechanism, designed to be accurate and resilient to system time changes.
    -   `ui/`: All user interface components, built with `tkinter` and `customtkinter`.

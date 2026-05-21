# MeowGate 🐾

MeowGate is a custom integration for Home Assistant designed to track your 'cats' movements in and out of the house using a simple door sensor. By analyzing the duration the door stays open, MeowGate intelligently assigns passages to specific cats and tracks their individual statistics.

## ✨ Features

- **Multi-Cat Support:** Track up to 6 cats with individual profiles.
- **Custom Profile Pictures:** Easily upload and select your own cat pictures from `config/www/meowgate/cats/`.
- **Bayesian Probability Engine (V3):** Uses advanced statistical math (Gaussian distribution) based on median speed and standard deviation to accurately guess the cat, rather than simple strict rules!
- **Soft State Correction:** The algorithm gracefully handles cases where cats sneak out a window, dynamically adjusting probabilities instead of getting stuck in an invalid state.
- **Nightly Data Optimization:** A built-in routine runs automatically at 3:00 AM every night to remove anomalous outlier data and clean up old unassigned events, keeping predictions lightning fast and accurate.
- **Human Door Filter:** Configurable `max_duration` (defaults to 15s) automatically ignores times when a human holds the door open, preventing bad data from polluting the learning model.
- **Custom Services:** Includes powerful `meowgate.set_location` and `meowgate.learn_event` services so you can build your own automations (e.g., RFID backup scanning or manual dashboard buttons).
- **Unassigned Events Management:** If an event can't be confidently assigned to a specific cat, it's flagged as "unassigned". You can manually review and assign these events directly from the integration's configuration options!
- **Rich Statistics:** Creates multiple sensors for each cat, including:
  - Current Location (Inside / Outside / Unknown)
  - Passes Today
  - Average Inside / Outside Session Times
  - Total Inside / Outside Time Today
  - Average Door Passing Durations (In / Out / Combined)
- **Global Event Log:** A master sensor keeping track of the last 100 door events.

## 🛠️ Installation

### Manual Installation

1. Download the `meowgate` folder from this repository.
2. Copy the `meowgate` folder into your Home Assistant's `custom_components` directory (`config/custom_components/meowgate/`).
3. Restart Home Assistant.
4. Go to **Settings** > **Devices & Services** > **Add Integration** and search for "MeowGate".

### Custom Images

To use your own cat images:
1. Create a folder named `cats` inside your Home Assistant `www` directory (`config/www/meowgate/cats/`).
2. Place your images (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`) inside this folder.
3. They will automatically appear in the dropdown menu when configuring your cats!

## ⚙️ Configuration

MeowGate is fully configured via the Home Assistant UI.

1. **Initial Setup:**
   - Select your door sensor (must be a `binary_sensor`).
   - Choose the number of cats you want to track.
   - Define the minimum duration (in milliseconds) for a door opening to be considered a valid pass (default is 500ms).
2. **Cat Profiles:**
   - Name each cat.
   - Select an image for each cat from the dynamically loaded list.

## 📝 Managing Unassigned Events

Sometimes, MeowGate might not be sure which cat passed through the door (e.g., if the duration was unusual). When this happens:
1. The **"Nicht zugewiesene Messungen"** (Unassigned Measurements) sensor will increase.
2. Go to **Settings** > **Devices & Services** > **MeowGate** and click **Configure**.
3. After the cat profile settings, you will be presented with a menu to manually assign these pending events to the correct cat and direction.
4. Once assigned, the cat's statistics and learning model will update automatically!

## 🤝 Contributing

Contributions, issues, and feature requests are welcome! Feel free to check the issues page.

---
*Created with ❤️ for smart home enthusiasts and their feline friends.*

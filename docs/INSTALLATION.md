# Installation

## Requirements

- Home Assistant 2026.10 or newer, any installation type with Bluetooth.
- A Bluetooth adapter, or an ESPHome Bluetooth proxy with `active: true`
  ([example](../examples/esphome-bluetooth-proxy.yaml)), within reach of the base.
  Shelly devices can hear the thermometer but not connect to it.
- A thermometer that shows up as `JOYBIBIQ`. Sobczyk models that use the CHEFBBQ app are
  not supported.

## With HACS

1. Open HACS, then three dots > **Custom repositories**.
2. Add `https://github.com/patricklind/Sobczyk-CS5225-HA-Integration` with the type **Integration**.
3. Open **Sobczyk CS5225** in HACS and choose **Download**. See
   [versions in HACS](#versions-in-hacs) about the version it offers.
4. Restart Home Assistant.

HACS shows new versions as updates. Restart Home Assistant after each update. Read the
[changelog](../CHANGELOG.md) first; it marks breaking changes.

### Versions in HACS

All releases are pre-releases for now. HACS ignores those unless you ask for them, and
offers the newest commit instead, such as `b7458ec`. To get the releases:

1. Go to **Settings > Devices & services > Entities** and search for `sobczyk`. Show
   disabled entities in the filter.
2. Open the switch **Pre-release** that belongs to HACS, enable it, and wait half a minute.
3. Turn the switch on.

HACS then compares version numbers, and commits no longer show up as updates.

## Manually

1. Download `sobczyk_cs5225.zip` from the [releases](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases).
2. Create the folder `custom_components/sobczyk_cs5225` in the folder that has
   `configuration.yaml`.
3. Unpack the ZIP into it, so that `manifest.json` is directly in that folder.
4. Restart Home Assistant.

To update, delete the contents of the folder and repeat the steps.

## Setup

1. Turn on the base and take the probe out.
2. Close the JOYBIBIQ app on every phone. The base accepts one connection at a time.
3. Go to **Settings > Devices & services**. The thermometer is listed as discovered;
   choose **Add**. If it is not, choose **Add integration** and search for
   *Sobczyk CS5225*.

Home Assistant connects once to check the data format. This can take a minute.

Repeat the setup for each thermometer. Several can be connected at once, as long as the
adapters and proxies have enough free connections. An ESP32 usually has three.

## Options

**Settings > Devices & services > Sobczyk CS5225 > Configure**:

| Option | Meaning |
|---|---|
| Cooking helper | Adds the calculated entities |
| Connection timeout | How long one attempt may take |
| Data expires after | When a reading without news becomes unavailable |

## Dashboard, automations and blueprints

- [dashboard.yaml](../examples/dashboard.yaml) uses built-in cards only.
- [Mushroom](../examples/dashboard-mushroom.yaml) and
  [ApexCharts](../examples/dashboard-apexcharts.yaml) cards are optional.
- [automations.yaml](../examples/automations.yaml) has examples to copy.
- Blueprints: go to **Settings > Automations & scenes > Blueprints > Import blueprint**
  and paste one of these:
  - `https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/blueprints/automation/sobczyk_cs5225/target_reached.yaml`
  - `https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/blueprints/automation/sobczyk_cs5225/signal_lost.yaml`
  - `https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/blueprints/automation/sobczyk_cs5225/low_battery.yaml`

Entity IDs contain the end of the thermometer's address, so replace those in the examples
with your own. Installations made before 0.1.0-alpha.3 can have IDs in Danish. To get the
English ones, open the device and choose **Menu > Recreate entity IDs**, then update
dashboards and automations that use the old ones.

## Removal

Delete the entry under **Settings > Devices & services**, remove the integration in HACS
or delete its folder, and restart Home Assistant. Stored sessions are deleted together
with the entry.

<p align="center">
  <img src="https://raw.githubusercontent.com/carsso/ha-securpost-community/main/custom_components/securpost_app/brand/icon.png" alt="" width="110">
</p>

<h1 align="center">Securpost Community</h1>

<p align="center">
  Unofficial Home Assistant integration for Securpost mailboxes, with photos of what's inside.
</p>

<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace/#custom-repositories"><img src="https://img.shields.io/badge/Marketplace-custom-ff6d10" alt="Marketplace custom repository"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.5.4%2B-18bcf2" alt="Home Assistant 2026.5.4 or later">
  <a href="https://github.com/carsso/ha-securpost-community/actions/workflows/validate.yml"><img src="https://github.com/carsso/ha-securpost-community/actions/workflows/validate.yml/badge.svg?branch=main" alt="Validate"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="MIT license"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/carsso/ha-securpost-community/main/docs/images/dashboard-dark.webp">
    <img src="https://raw.githubusercontent.com/carsso/ha-securpost-community/main/docs/images/dashboard-light.webp" alt="Dashboard card with the mailbox photo, its content, the number of deliveries waiting and the battery level" width="480">
  </picture>
</p>

<p align="center"><sub>Screenshots use demo data, and the mailbox photo is an illustration.</sub></p>

> [!NOTE]
> This is an unofficial fork of
> [Securpost's own integration](https://github.com/NovleeSAS/securpost-integration-ha).
> Securpost does not make, endorse or support it. The Securpost name and logo
> belong to Securpost.

## Which integration do you need?

The official integration connects through OAuth, which gives no access to the
content photos ([issue #2](https://github.com/NovleeSAS/securpost-integration-ha/issues/2)).
This one signs in like the mobile app does, so it can read more.

| | Official | Community |
|---|:---:|:---:|
| Mailbox content and deliveries waiting | ✅ | ✅ |
| Event for automations | ✅ | ✅ |
| Content photos (Securpost Premium) | ❌ | ✅ |
| Battery, connection and notification settings | ❌ | ✅ |
| Every event when several land between two polls | ❌ | ✅ |
| Sign-in | OAuth | Email and password, stored in Home Assistant |
| API | Published for integrations | The mobile app's, which can change without notice |

You can run both side by side. You then get two devices per mailbox, so rename
one to tell them apart.

## Install

The integration installs from the
[Marketplace](https://www.home-assistant.io/integrations/marketplace/), built
into Home Assistant since 2026.11. It is not in the catalog, so the Marketplace
asks you to connect a GitHub account to add it.

1. Open the repository in the Marketplace and select **Install**.

   [![Open in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=carsso&repository=ha-securpost-community&category=integration)

2. Restart Home Assistant if it asks you to.
3. Add the integration and sign in with your Securpost email and password. If
   your account uses two-factor authentication, you are asked for the code.

   [![Add Integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=securpost_app)

<p align="center">
  <img src="https://raw.githubusercontent.com/carsso/ha-securpost-community/main/docs/images/sign-in.webp" alt="Sign-in dialog asking for the Securpost email and password" width="420">
</p>

Your mailboxes are added on their own, including any you pair later.

<details>
<summary>The buttons don't work?</summary>

Go to **Settings → Marketplace**, select **Add from link** and enter
`carsso/ha-securpost-community`. Open Securpost Community in the list and
install it. Then go to **Settings → Devices & services → Add integration** and
search for it.

</details>

<details>
<summary>Home Assistant older than 2026.11?</summary>

The integration works from Home Assistant 2026.5.4. Without the Marketplace,
install it with [HACS](https://hacs.xyz): open **⋮ → Custom repositories**, paste
`https://github.com/carsso/ha-securpost-community` and pick the **Integration**
type. HACS installs move to the Marketplace on their own when you upgrade.

</details>

## Entities

<p align="center">
  <img src="https://raw.githubusercontent.com/carsso/ha-securpost-community/main/docs/images/device.webp" alt="Device page of a mailbox with all its entities" width="420">
</p>

Each mailbox is a device. For one called "Front door":

| Entity | What it tells you |
|---|---|
| `sensor.front_door_mailbox_content` | Last thing detected: letter, parcel, empty or unknown |
| `sensor.front_door_packages_awaiting` | Deliveries waiting to be picked up |
| `event.front_door_mailbox_event` | Fires on each mailbox event, for [automations](#automations) |
| `image.front_door_mailbox_content_photo` | [Photo](#content-photos) taken for the latest event |

And seven diagnostic entities:

| Entity | What it tells you |
|---|---|
| `sensor.front_door_battery` | Battery level at the mailbox's last wake-up |
| `binary_sensor.front_door_battery_low` | The mailbox's own low-battery warning |
| `binary_sensor.front_door_connection` | Whether the mailbox is still reporting |
| `binary_sensor.front_door_securpost_premium` | Whether this mailbox has an active subscription |
| `binary_sensor.front_door_email_notifications` | Whether Securpost emails you, with the addresses in `recipients` |
| `binary_sensor.front_door_push_notifications` | Whether Securpost notifies you in its app |
| `sensor.front_door_reminder_interval` | Days before Securpost reminds you about waiting mail |

The notification settings are read-only: change them in the Securpost app.
The addresses in `recipients` end up in your recorder database.

## Dashboard

The card at the top of this page uses only built-in cards:

```yaml
type: vertical-stack
cards:
  - type: picture-entity
    entity: image.front_door_mailbox_content_photo
    show_name: false
    show_state: false
  - type: grid
    columns: 3
    square: false
    cards:
      - type: tile
        entity: sensor.front_door_mailbox_content
        name: Content
        color: orange
        vertical: true
      - type: tile
        entity: sensor.front_door_packages_awaiting
        name: Waiting
        color: orange
        vertical: true
      - type: tile
        entity: sensor.front_door_battery
        name: Battery
        color: green
        vertical: true
```

## Automations

Get a notification with the photo when mail arrives:

```yaml
alias: Mail arrived
mode: queued
triggers:
  - trigger: state
    entity_id: event.front_door_mailbox_event
    not_from: unavailable
conditions:
  - "{{ trigger.to_state.attributes.device_content in ['LETTER', 'PARCEL'] }}"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: You've got mail
      message: "New {{ trigger.to_state.attributes.device_content | lower }} in the mailbox"
      data:
        image: /api/image_proxy/image.front_door_mailbox_content_photo
```

Keep `not_from: unavailable`: without it, you get the last notification again
each time the connection to Securpost comes back.

<details>
<summary>Evening reminder if nobody emptied the mailbox</summary>

```yaml
alias: Mail still waiting
triggers:
  - trigger: time
    at: "19:00:00"
conditions:
  - condition: numeric_state
    entity_id: sensor.front_door_packages_awaiting
    above: 0
actions:
  - action: notify.mobile_app_your_phone
    data:
      message: "{{ states('sensor.front_door_packages_awaiting') }} waiting in the mailbox"
```

</details>

<details>
<summary>Low battery warning</summary>

```yaml
alias: Mailbox battery low
triggers:
  - trigger: state
    entity_id: binary_sensor.front_door_battery_low
    from: "off"
    to: "on"
actions:
  - action: notify.mobile_app_your_phone
    data:
      message: "Mailbox battery is at {{ states('sensor.front_door_battery') }}%"
```

</details>

### Event attributes

| Attribute | Values |
|---|---|
| `event_type` | `mailbox_closed`, `mailbox_open`, `unknown` |
| `device_state` | `MAILBOX_CLOSED`, `MAILBOX_OPEN`, `UNKNOWN` |
| `trigger` | `DETECTION`, `DEVICE_INIT`, `UNKNOWN` |
| `device_content` | `LETTER`, `PARCEL`, `EMPTY`, `UNKNOWN` or `null` |
| `id`, `created_at` | The event's id and timestamp |

## Good to know

### Content photos

Securpost only serves photos to Premium subscribers. Without a subscription,
the image entity exists but stays empty. Each photo is downloaded the first
time Home Assistant displays it, then cached until the next event. If it isn't
ready yet, Home Assistant asks again the next time it displays the entity.

The mailbox sometimes sends a reduced photo so the notification gets through.
The `resolution` attribute of the image entity is then `LOW`.

### Updates

Securpost is polled once a minute, or as little as every 15 minutes if it
rate-limits the integration. When several events land between two polls, they
all fire, oldest first, up to ten per mailbox. Events from before Home
Assistant started never fire.

### Your credentials

Home Assistant keeps your Securpost email and password so it can renew the
session without asking you. Like for any integration, they are stored in plain
text in `.storage/core.config_entries`. If Securpost rejects the session, Home
Assistant asks you to sign in again.

You can connect one Securpost account per Home Assistant instance.

## Support

[Open an issue](https://github.com/carsso/ha-securpost-community/issues) here,
even if you are not sure which integration is at fault. Securpost cannot help
with this one.

Attach the diagnostics file from the integration's menu in Home Assistant. It
holds what the Securpost API returns, with names, addresses, emails, ids and
links masked.

## Development

With Python 3.14, in a virtual environment:

```console
pip install pytest-homeassistant pytest-cov ruff
pytest --cov
ruff check . && ruff format .
```

The tests load the integration in a real Home Assistant, against a fake Securpost
API that follows the live one's rules. For example, a POST carrying a session
cookie must present a trusted `Origin` header. CI runs them on the latest Home
Assistant and on the oldest supported version.

To release, change `version` in `manifest.json` and push to `main`. Once the
checks pass, the workflow creates the tag and the GitHub release. A version like
`2.1.0b1` is published as a pre-release. Any other push releases nothing.

## License

MIT, see [LICENSE](./LICENSE).

# Game rooms

Import a blueprint from the README and choose your own devices. Examples use fictional entities. Each action list is optional. Test with a private target before sharing gaming activity with anyone.

## Start a game

Choose the exact game in **GameLedger game started scene**. Case and surrounding spaces in the filter are ignored. Pick scenes for both ends if you want the room to return to a specific lighting preset. In **Other actions when a game starts**, you could select a receiver input.

```yaml
- action: media_player.select_source
  target:
    entity_id: media_player.den_receiver
  data:
    source: Console
```

## Announce a rare achievement

Select a rarity threshold in **GameLedger rare achievement**, choose a phone for the built-in notification or add a speaker action. The speaker may interrupt current audio.

```yaml
- action: tts.speak
  target:
    entity_id: tts.local_voice
  data:
    media_player_entity_id: media_player.den
    message: "{{ achievement }} in {{ game }}. Only {{ rarity }} percent of players have it."
```

## Send a weekly report

Choose a phone in the weekly report blueprint. If you also have a Discord notifier set up, an optional action can send the report to a private channel. Replace the notifier name and the example channel ID. Household reports include other players.

```yaml
- action: notify.discord
  data:
    target: ["123456789012345678"]
    message: "{{ title }} — {{ message }}"
```

## Session energy

Use a dedicated cumulative meter in kWh, set a fixed price per kWh and choose one platform and player. The result includes everything on that meter between the readings. Meter reporting delays can shift consumption across session boundaries. The automation waits for a matching session end for up to 24 hours. It skips overlapping starts, invalid readings and negative differences. A restart or automation reload cancels the wait.

```yaml
- action: notify.mobile_app_example
  data:
    title: "{{ game }} · {{ minutes }} min"
    message: "{{ kwh }} kWh · {{ cost }} at your configured rate"
```

# Game rooms

## Try the room without devices

On Home, choose **Game room** next to **View game**. Cinema, Focus and Late night set the simulated light level, audio output, volume and screen brightness. Adjust each slider to preview the effect. The glow comes from the game artwork, with a theme color when artwork is unavailable. Close the preview to reset it. The panel sends no device commands, plays no sound and saves no settings here.

**Wall display** fills the Games page. It follows the first active game matching the platform filter, then shows the latest closed session. To keep a particular session on screen, pick it from the last 100 completed sessions in the loaded history. **Back to controls** returns to the same preview. Escape closes it.

The recap counts dated unlocks on that platform copy from the start up to, but excluding, the effective session end. It shows up to two names and compares the duration with the median of earlier sessions on the same copy in the list.

The estimate uses elapsed hours × average watts ÷ 1,000, then multiplies kWh by your price per kWh. The example uses 320 W and 0.16 per kWh. Change these to your own figures. The estimate follows corrected time. It cannot infer a device’s consumption from its brightness or volume. For readings from a dedicated meter, see [Session energy](#session-energy).

## Optional automations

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

Use a dedicated cumulative meter in kWh, set a fixed price per kWh and choose one platform and player. The result includes everything on that meter between the readings. Meter reporting delays can shift consumption across session boundaries. The automation waits for a matching session end for up to 24 hours. Use one automation per meter. Starts from other players and platforms are ignored. The automation watches for decreases, a changed reset timestamp, invalid readings and unit changes. Any of those observations cancels the report, even if the reading later recovers. A restart or automation reload cancels the wait.

When a single poll detects a game switch, the new start carries the previous session’s start time. This lets the next session begin while the first report finishes. Keep report actions short. At most two runs can be active during a handoff. Older versions without this event field can skip the following game. A shared meter cannot separate simultaneous devices, and a reset between sensor updates may go undetected.

```yaml
- action: notify.mobile_app_example
  data:
    title: "{{ game }} · {{ minutes }} min"
    message: "{{ kwh }} kWh · {{ cost }} at your configured rate"
```

## Room restoration testing

The existing game-started blueprint runs the start and end actions you choose for each game. An end scene applies a fixed preset. For example, two overlapping sessions can each trigger that preset independently.

The separate restoration prototype runs only in the test suite. It listens to the selected Playing sensors, takes one temporary lighting snapshot and selects an input on an already active receiver. It waits for the input change before dimming the lights and for all players to stop before restoring them. Restoring just the receiver input avoids replaying media or changing volume. A missing device, a new input or a manual brightness change can prevent restoration.

The simulator waits up to ten seconds for each input change. During that wait a lamp update invalidates the saved lighting state. If someone starts playing again, the input switches elsewhere or the receiver starts playback while returning to the old input, the simulator leaves the lights alone. A missed acknowledgement can leave the room partly changed. Check the input and lights manually in that case.

Run `pytest tests/test_room_restoration.py tests/test_blueprints.py` with the test dependencies installed. These tests use fictional devices. They never connect to a household.

Before enabling a real room, verify the following on isolated hardware with permission to operate it.

1. Record the original lamp power, brightness, receiver input, volume and measurement units. Check manual recovery first. Use a dedicated cumulative kWh sensor.
2. Start one test game, then a second player. Stop one game and verify that the other player keeps the room. Stop the last game and check the original lamp state and input. Check volume and playback separately.
3. Repeat with an offline lamp, a powered-off receiver, an absent input and a manual brightness change. Check for unexpected commands. Test delayed acknowledgements and interrupted runs. Temporary scenes and waits cannot guarantee recovery after a restart, reload or timeout.
4. Compare meter readings with the reported energy. Test reset and unavailable readings with a simulated sensor. Record the results before promoting the prototype.

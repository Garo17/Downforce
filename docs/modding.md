# Mod the GP1 campaign

> In the C++ game, press **I** in the garage to manage circuits and data packs, or **P** during founding to choose a pack. Follow [the native circuit guide](native.md#circuits-and-data-packs). This page documents the data format and example roster.

Put a UTF-8 JSON file named `gp1.json` in the DOWNFORCE data folder. Set `DOWNFORCE_HOME` to use a different folder. The default on Windows is `%LOCALAPPDATA%\Downforce`.

The [Harbour preset](../examples/harbour-gp1.json) uses bundled circuits and supplies an original roster, rivals, sponsors, colours, research projects and scoring. For a separate test career, run these commands in a fresh PowerShell window from the source repository.

```powershell
$env:DOWNFORCE_HOME = Join-Path $env:TEMP ('Harbour-' + [guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $env:DOWNFORCE_HOME | Out-Null
Copy-Item -LiteralPath .\examples\harbour-gp1.json -Destination (Join-Path $env:DOWNFORCE_HOME 'gp1.json')
.\build\native\DOWNFORCE-GL.exe --campaign
```

[Build the game](native.md#build-and-test) first if the local executable is missing. Keep the profile path to reopen that career.

The campaign opens on the charter. Press **Esc** to choose your team name on the founding page. **F4** returns to the charter. Press **Enter** to sign. The historical heats use bundled venues and lead into your first GP1 season in 1967.

The career save contains the campaign settings that were in effect when you signed. To try an edited pack, open a new charter. Keep the `circuits` and `portraits` folders alongside the save when moving it to a new data folder. The game reads these assets from disk during play.

## Edit the preset

Use [the bundled settings](../downforce/data/campaign.json) as a reference. Save your changes in the data folder as `gp1.json`. An omitted field inherits its bundled value. The `engines`, `components` and `rules` objects also inherit individual omitted keys. Other lists and objects replace the whole corresponding field. Use unique keys and keep the file under 512,000 bytes. If the charter reports an invalid `gp1.json`, check the JSON syntax, field names and ranges in this guide.

| Field | What to enter |
| --- | --- |
| `rivals` | Two distinct constructor names in team order, or `[]` to generate them. Use 2–14 characters, starting with an ASCII letter or digit. Names can also contain spaces, `&`, apostrophes, periods, commas and hyphens. Choose a separate name for your own constructor on the founding page. |
| `roster` | Twelve names in the opening driver pool, or `[]` to generate them. Give each driver a first and last name with a unique final surname and at most 30 characters in the full name. |
| `liveries` | Three `[red, green, blue]` rows in order for your team and the two rivals. Use whole numbers from 0 to 255. Use `[]` for the usual colours. |
| `portraits` | An object mapping exact driver names to PNG filenames. |
| `sponsors` | One to 24 records with a unique `name` up to 20 characters, a `trade` up to 16 characters, a `nation` index, a `retainer` from 5 to 80 in thousands of pounds and a `condition`. The conditions are `driver`, `appearance`, `entry`, `supplier` and `person`. Sign a contract at the Commercial desk to place the sponsor on the car. |
| `countries` | Four to 24 records with a unique `name`, a `capital` and a `bloc` up to 20 characters each. Give each an `east` and `north` coordinate from −20,000 to 20,000 and an `industry` and `tradition` rating from 1 to 5. Country indexes start at zero and are used by `venues` and `sponsors`. |
| `calendar` | Twelve distinct circuit stems in race order. Each must appear in `venues`. Venue contracts can replace hosts in later seasons. |
| `venues` | An object mapping 12–36 circuit stems to host country indexes. Any venue outside the opening calendar can bid for a future race. Include a circuit file for every venue. |

### Add a driver portrait

Save `Nora Fenwick.png` in the `portraits` subfolder of the data folder to use it with the sample roster. Keep the name in `portraits` exactly as it appears in the roster. A filename can have 1–48 ASCII letters, digits, spaces, underscores or hyphens before `.png`. Use a PNG up to 16 MB and 8 million pixels, with neither side longer than 4,096 pixels. The portrait is fitted into a 240 × 238 panel. The game uses its generated portrait when the PNG is missing or unreadable.

### Add a circuit

Create the `circuits` subfolder inside the data folder. Use the [circuit editor](native.md#circuits-and-data-packs) and save the finished layout there. For `Sable Quay.json`, add `"Sable Quay": 1` to `venues` and replace one stem in `calendar` with `"Sable Quay"`. The `1` selects the second country. Use 1–36 ASCII letters, digits, spaces, underscores or hyphens for a stem, starting with a letter or digit.

Each stem resolves to a `.png` or `.json` in the local `circuits` folder first, then in the bundled circuits. A PNG wins if both formats share a stem in the same folder. Local files with a bundled stem replace that course in the campaign, including historical heats at that venue.

## Change engineering and scoring

All numeric values in the pack are whole numbers.

| Field | Settings |
| --- | --- |
| `engines` | `works_hp` adds 0–40 hp to the Works engine. `lease_cost`, `factory_cost` and `customer_fee` set base prices from 1 to 120 in thousands of pounds. `wear_percent` sets a 65–150 percent wear multiplier for Works engines and contributes to in-house engine wear. |
| `components` | `mass_kg` adds −100 to 100 kg of dry mass. `grip_per_mille` adds −100 to 100 thousandths of chassis grip. `batch_risk` sets a 0–100 percent chance of a component batch defect with normal reliability. |
| `technology` | Three to 48 uniquely named research designs, including at least one design for each `target` of `Power`, `Corners` and `Endurance`. Each record has a `name` up to 24 characters and `hp`, `kg`, `grip` and `wear` values from −35 to 35. `grip` is in thousandths and `wear` is a percentage change. The Engineering desk develops these concepts into installable parts, with the final effects depending on the quality of the design. |
| `rules` | Set `refuelling` to `period` for the era rule, or use `allowed` or `banned`. Set `safety` from 1 to 5 for the opening safety level and `testing_limit` from 1 to 20 for extra research tests before federation adjustments. |
| `rules.points` and `rules.drop` | Supply six scores from first to sixth place in descending order, allowing ties. The winner must earn 1–50 and the last score must be at least zero. `drop` removes the lowest 0–11 round scores from each driver's final points total. Constructors count points from all rounds. |

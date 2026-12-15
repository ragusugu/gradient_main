# Macro blocks and the micro blocks they use

A macro block is a folder under `blocks/` (one job in a pipeline). Its micro blocks are the small modules inside the folder that do one step of that job. Each macro block also holds `block.py` (the contract), `settings.py` (its arguments), `manifest.yaml` and tests; the helper files `workspace.py`, `paths.py`, `channels.py`, `stages.py` and `schedule_settings.py` open the run folder and read the settings.

| Macro block | Micro block (module) | What it does |
|---|---|---|
| fast_ad_plan | `ad_planner.py` | Stage 7: how many ad spots of each break (films and episodes) carry ads, and how many carry promos. |
|  | `prompt_loader.py` | Loads an agent prompt from prompts/<name>.md and fills its {{placeholders}}. |
| fast_filter_themes | `calendar_themes.py` | Calendar themes: the festivals, ceremonies and national days of data/out/predict/events.csv, as themes for stage 1. |
|  | `prompt_loader.py` | Loads an agent prompt from prompts/<name>.md and fills its {{placeholders}}. |
|  | `theme_filter.py` | Removes trend themes that have nothing to do with movies and episodes, in two stages, and records how and when. |
| fast_launch_request | `launch.py` | The launch package of a FAST channel: what the programming head approves, and the JSON file an approval writes. |
| fast_rights_split | `channel_rules.py` | Which archive titles a channel can carry: the title is in the channel's language and state and in one of its genres. |
|  | `contract_tool.py` | Contract tool: looks up what the contracts say about a title and decides whether a channel may carry it. |
|  | `rights_split.py` | Stage 5: splits the movie list of stage 3 by channel and by rights, for the channels asked for (FC01 by default). |
| fast_schedule_pool | `break_plan.py` | Break calculator: where the breaks fall inside a film, how long the film is on air, and how many ad spots a break holds. |
|  | `calendar_themes.py` | Calendar themes: the festivals, ceremonies and national days of data/out/predict/events.csv, as themes for stage 1. |
|  | `channel_rules.py` | Which archive titles a channel can carry: the title is in the channel's language and state and in one of its genres. |
|  | `contract_tool.py` | Contract tool: looks up what the contracts say about a title and decides whether a channel may carry it. |
|  | `film_tracker.py` | Film track record: what each film of a channel has done on air, for the agent that plans the week. |
|  | `schedule_pool.py` | The pool of titles a channel may schedule, each with ONE theme of its own, and the themes the week is planned on. |
|  | `split_movies.py` | Splits the archive titles (movies and episodes) among the themes that passed the filter, and saves the split. |
|  | `time_slots.py` | Stage 4: which time slot of the day has the most viewing hours for movies and for episodes, channel by channel, as JSON. |
|  | `title_status.py` | Title status: pause a title that performs poorly, try it again later, retire it if it is still poor. |
|  | `week_clock.py` | The clock of a channel's week: lays a day's ordered titles on the clock and checks every rule. Pure code, any channel. |
| fast_schedule_week | `agent_brief.py` | The brief the scheduling agent reads: what the files in out/ mean, the week, the themes and the rules. |
|  | `break_plan.py` | Break calculator: where the breaks fall inside a film, how long the film is on air, and how many ad spots a break holds. |
|  | `film_tracker.py` | Film track record: what each film of a channel has done on air, for the agent that plans the week. |
|  | `prompt_loader.py` | Loads an agent prompt from prompts/<name>.md and fills its {{placeholders}}. |
|  | `schedule_tools.py` | The tools of the scheduling agent, for any channel: look titles up, see a film's record and breaks, fill a gap, check a draft day. |
|  | `schedule_week.py` | Stage 6: plans the channel's week, day by day, and writes it. |
|  | `time_slots.py` | Stage 4: which time slot of the day has the most viewing hours for movies and for episodes, channel by channel, as JSON. |
|  | `week_clock.py` | The clock of a channel's week: lays a day's ordered titles on the clock and checks every rule. Pure code, any channel. |
| fast_split_movies | `split_movies.py` | Splits the archive titles (movies and episodes) among the themes that passed the filter, and saves the split. |
| fast_time_slots | `time_slots.py` | Stage 4: which time slot of the day has the most viewing hours for movies and for episodes, channel by channel, as JSON. |
| fast_title_status | `break_plan.py` | Break calculator: where the breaks fall inside a film, how long the film is on air, and how many ad spots a break holds. |
|  | `title_status.py` | Title status: pause a title that performs poorly, try it again later, retire it if it is still poor. |
|  | `week_clock.py` | The clock of a channel's week: lays a day's ordered titles on the clock and checks every rule. Pure code, any channel. |
| predict_ask_agent | `prompt_loader.py` | Loads an agent prompt from prompts/<name>.md and fills its {{placeholders}}. |

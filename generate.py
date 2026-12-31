#!/usr/bin/env python3
"""Have a local model write the phrases people say for each action.

The action is chosen first and the phrases are written for it, so every phrase
comes with its right answer. Usage: generate.py <train|check|missed> <out.jsonl> <rounds>, or generate.py names <out.json>
"""
import concurrent.futures, json, os, random, re, sys, urllib.request

URL = os.environ.get("MODEL_URL", "http://127.0.0.1:11434/v1") + "/chat/completions"
MODEL, KEY = os.environ["MODEL"], os.environ.get("MODEL_KEY", "")

# Words that go into a phrase. The second half of each list is kept for the check, and never trained on.
SLOTS = {
  "app": "browser|terminal|text editor|file manager|Spotify|HEY|Basecamp|calculator|Obsidian|Signal|Discord|Zed|Neovim|LibreOffice Writer|Steam|OBS Studio|Kdenlive|YouTube|ChatGPT|WhatsApp|Figma|Zoom|Slack|1Password|Pinta|GitHub|btop|Typora|Chrome|Firefox|camera|calendar|Google Maps|X|mail"
         "|Blender|GIMP|Inkscape|Telegram|VLC|Thunderbird|VS Code|Cursor|Notion|Linear|Audacity|Krita|Lutris|Docker|Google Photos|contacts|music player|image viewer",
  "url": "github.com|news.ycombinator.com|omarchy.org|reddit.com|bbc.co.uk|wikipedia.org|amazon.com|dr.dk|nytimes.com|rubyonrails.org|world.hey.com|localhost:3000|archlinux.org|twitch.tv|example.com|netflix.com"
         "|stackoverflow.com|theverge.com|hyprland.org|ebay.com|spiegel.de|lobste.rs|python.org|imdb.com",
  "query": "cheap flights to Lisbon|best mechanical keyboards|how to sharpen a knife|weather radar|lo-fi beats|Arch Linux wiki pipewire|Formula 1 results|sourdough recipe|Rails 8 release notes|vegetarian lasagna|hyprland dotfiles|standing desk reviews|Miles Davis live|used Porsche 911|noise cancelling headphones|kubernetes tutorial"
           "|Copenhagen hotels|guitar tabs|rust web frameworks|marathon training plan|jazz piano lessons|electric bikes|neovim config|how to tie a tie",
  "theme": "Tokyo Night|Catppuccin|Gruvbox|Nord|Everforest|Rose Pine|Kanagawa|Matte Black|Osaka Jade|Ristretto|Bound|Omarchy 95|Catppuccin Latte|Flexoki Light"
           "|Ethereal|Hackerman|Miasma|Vantablack|White|Lumon",
  "text": "hello world|I'll be there in ten minutes|thanks for the update|git status|my address is 12 Main Street|meeting moved to Tuesday|sudo pacman -Syu|see you tomorrow|the quick brown fox|yes please|approved"
          "|happy birthday Anna|let me check and get back to you|npm run build|lunch at noon|sounds good to me",
  "label": "pasta|laundry|tea|stand up|call mom|pizza|the oven|a break|coffee|the meeting" "|eggs|bread|stretching|the washing machine",
}
SLOTS = {name: values.split("|") for name, values in SLOTS.items()}
HELD_BACK = {"app": 16, "url": 8, "query": 8, "theme": 6, "text": 5, "label": 4}

def slot(name, split):
  values, kept = SLOTS[name], HELD_BACK[name]
  return random.choice(values[-kept:] if split == "check" else values[:-kept])

def number(low, high):
  return random.randint(low, high)

# What to do, and what the person wants. A {} in the wish is filled with the value, which the phrase must contain.
FIXED = [
  ("adjust_audio", {"action": "mute"}, "the sound muted / silenced"),
  ("adjust_audio", {"action": "unmute"}, "the sound back on after it was muted"),
  ("adjust_audio", {"action": "up"}, "the volume louder, without saying a number"),
  ("adjust_audio", {"action": "down"}, "the volume quieter, without saying a number"),
  ("adjust_display", {"action": "up"}, "the screen brighter, without saying a number"),
  ("adjust_display", {"action": "down"}, "the screen dimmer, without saying a number"),
  ("adjust_display", {"action": "nightlight"}, "night light / the warm, less blue screen color switched on or off"),
  ("media_control", {"action": "play_pause"}, "the music or video that's already loaded paused or resumed, naming no song or artist"),
  ("media_control", {"action": "next"}, "to skip to the next song or track"),
  ("media_control", {"action": "previous"}, "to go back to the previous song or track"),
  ("media_control", {"action": "stop"}, "playback of the music stopped (say 'stop' together with music, playback, song or similar)"),
  ("media_control", {"action": "status"}, "to know which song is playing right now"),
  ("window_action", {"action": "close"}, "the window they're looking at closed"),
  ("window_action", {"action": "fullscreen"}, "this window full screen, or out of full screen"),
  ("window_action", {"action": "float"}, "this window floating, or back in the tiling"),
  ("window_action", {"action": "toggle_split"}, "the window split direction changed between side by side and stacked"),
  ("window_action", {"action": "center"}, "this window centered on the screen"),
  ("window_action", {"action": "focus_left"}, "focus moved to the window on the left"),
  ("window_action", {"action": "focus_right"}, "focus moved to the window on the right"),
  ("window_action", {"action": "focus_up"}, "focus moved to the window above"),
  ("window_action", {"action": "focus_down"}, "focus moved to the window below"),
  ("window_action", {"action": "swap_left"}, "this window to trade places with the window to its left, on the same screen"),
  ("window_action", {"action": "swap_right"}, "this window to trade places with the window to its right, on the same screen"),
  ("switch_workspace", {"target": "next"}, "to go to the next workspace"),
  ("switch_workspace", {"target": "previous"}, "to go to the previous workspace, the one before this"),
  ("set_theme", {"theme": "next_background"}, "a different wallpaper / the next background picture, not another theme"),
  ("desktop_action", {"action": "screenshot"}, "a screenshot taken"),
  ("desktop_action", {"action": "screenrecord"}, "a screen recording started or stopped"),
  ("desktop_action", {"action": "color_picker"}, "the color picker, to pick a color off the screen"),
  ("desktop_action", {"action": "lock"}, "the computer or screen locked"),
  ("desktop_action", {"action": "screensaver"}, "the screensaver started"),
  ("desktop_action", {"action": "battery"}, "to know how much battery is left"),
  ("desktop_action", {"action": "time"}, "to know what time it is now, here"),
  ("desktop_action", {"action": "date"}, "to know today's date or which day it is"),
  ("desktop_action", {"action": "power_performance"}, "the performance power profile, for full speed"),
  ("desktop_action", {"action": "power_balanced"}, "the balanced power profile"),
  ("desktop_action", {"action": "power_saver"}, "the power saver profile, to save battery"),
  ("desktop_action", {"action": "toggle_idle"}, "the computer kept awake, or allowed to sleep and lock by itself again"),
  ("desktop_action", {"action": "toggle_dnd"}, "do not disturb / notifications silenced or allowed again"),
  ("desktop_action", {"action": "toggle_bar"}, "the top bar hidden or shown"),
  ("desktop_action", {"action": "toggle_animations"}, "desktop animations turned on or off"),
  ("desktop_action", {"action": "clear_notifications"}, "the notifications on screen dismissed"),
  ("desktop_action", {"action": "cancel_tasks"}, "the task the assistant is working on in the background cancelled"),
  *[("open_panel", {"panel": panel}, wish) for panel, wish in {
    "audio": "the audio / sound settings panel opened", "bluetooth": "the Bluetooth panel opened, to connect a device",
    "network": "the network / Wi-Fi panel opened", "monitor": "the display / monitor settings panel opened",
    "clipboard": "the clipboard history opened", "emojis": "the emoji picker opened", "menu": "the Omarchy menu opened",
    "apps": "the app launcher / list of all apps opened", "weather": "the weather panel opened, saying panel, forecast or show the weather",
    "speedtest": "an internet speed test run", "power": "the power panel or power menu opened, to shut down or restart",
    "agents": "the agents panel opened, where coding agents are set up", "local-models": "the local models panel opened",
    "reminders": "the reminders panel or list opened"}.items()],
]
FILLED = [
  lambda s: ("open_app", {"name": (v := slot("app", s))}, "the app {} opened", v),
  lambda s: ("open_app", {"name": (v := slot("app", s))}, "to start using {}", v),
  lambda s: ("open_url", {"url": (v := slot("url", s))}, "the website {} opened", v),
  lambda s: ("open_url", {"url": (v := slot("url", s)), "private": True}, "the website {} opened in a private / incognito window", v),
  lambda s: ("web_search", {"query": (v := slot("query", s)), "engine": "google"}, "a web search for: {}", v),
  lambda s: ("web_search", {"query": (v := slot("query", s)), "engine": "youtube"}, "YouTube searched for: {}", v),
  lambda s: ("web_search", {"query": (v := slot("query", s)), "engine": "github"}, "public GitHub searched for: {}", v),
  lambda s: ("set_theme", {"theme": (v := slot("theme", s))}, "the desktop theme changed to {}", v),
  lambda s: ("adjust_audio", {"action": "set", "value": (v := number(0, 20) * 5)}, "the volume set to {} percent", v),
  lambda s: ("adjust_display", {"action": "set", "value": (v := number(1, 20) * 5)}, "the screen brightness set to {} percent", v),
  lambda s: ("switch_workspace", {"target": str(v := number(1, 10))}, "to go to workspace {}", v),
  lambda s: ("switch_workspace", {"target": str(v := number(1, 10))}, "workspace {} shown", v),
  lambda s: ("window_action", {"action": "move_workspace", "workspace": (v := number(1, 10))}, "this window sent to workspace {}", v),
  lambda s: ("desktop_action", {"action": "set_timer", "minutes": (v := random.choice([1, 2, 3, 5, 8, 10, 15, 20, 25, 30, 45, 60, 90]))}, "a timer for {} minutes, for nothing in particular", v),
  lambda s: (lambda minutes, label: ("desktop_action", {"action": "set_timer", "minutes": minutes, "label": label}, f"a timer for {minutes} minutes for {{}}", label))(number(2, 50), slot("label", s)),
  lambda s: ("dictate_text", {"text": (v := slot("text", s))}, "these exact words typed into the window they're in (say type, dictate, write out or enter): {}", v),
]
LOCAL, AGENT = ("escalate", {"target": "local"}), ("escalate", {"target": "agent"})
ASKED = [
  (*LOCAL, "to know a fact: history, science, geography, people, language"),
  (*LOCAL, "something explained, or how something works"),
  (*LOCAL, "an opinion, advice or a recommendation"),
  (*LOCAL, "a joke, a poem, a story, a toast or a short text written"),
  (*LOCAL, "to talk: they tell how their day was, what they feel or what they think, and ask for nothing"),
  (*LOCAL, "to know a fact about a named band, film, game or team, such as who made it or when (never what is playing now)"),
  (*LOCAL, "to know how to do something on their computer, rather than have it done"),
  (*LOCAL, "a translation, a definition or a spelling"),
  (*LOCAL, "a sum or conversion with several steps, units, percentages or money"),
  (*LOCAL, "to know the time, weather or date in another place or on another day"),
  (*LOCAL, "to talk about windows, volume, themes, workspaces, timers or screenshots as a subject, asking for no action. For example the windows of a house, a workspace at an office, the theme of a book"),
  (*LOCAL, "to tell a small story about something that happened earlier with an app, a song, a window or a setting, as a statement in the past tense and not a question"),
  (*LOCAL, "to explain that they do NOT want something done on the desktop, such as not closing or not muting something"),
  (*LOCAL, "something about a famous person, book or film whose name has a word such as open, close, lock, play, window or screen in it"),
  (*AGENT, "code written, fixed, reviewed or explained in their project"),
  (*AGENT, "something done with git: a commit, a branch, a pull request, a merge, or CI looked at"),
  (*AGENT, "files or folders found, renamed, moved, cleaned up or summarized"),
  (*AGENT, "their email read, searched, answered or sent"),
  (*AGENT, "their to-dos, calendar or projects changed or looked up"),
  (*AGENT, "a website used while signed in: something booked, bought, filled in or looked up in an account"),
  (*AGENT, "software installed, removed, updated or set up on this computer"),
  (*AGENT, "a problem with this computer found out about and fixed"),
  (*AGENT, "a server, deployment, database or log looked at"),
  (*AGENT, "several things done one after the other, where the first might be opening an app but the rest is work in it"),
]
SEEN = [
  ("see_screen", None, "the assistant to look at the screen and say what is on it"),
  ("see_screen", None, "the error message or dialog on the screen read or explained"),
  ("see_screen", None, "to know something about the picture, chart or page they're looking at (say this, here, or on my screen)"),
]
GREETED = [
  ("Hello.", "to greet the assistant"), ("You're welcome.", "to thank the assistant"),
  ("I'm here.", "to check that the assistant is there and hears them"), ("Goodbye.", "to say goodbye"),
]
# What was said just before, and what is said next, which only means something because of it.
def after(user, assistant):
  return [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]
FOLLOWED = [
  lambda s: ("switch_workspace", {"target": str(v := number(1, 10))}, "to go to workspace {} next, saying as little as possible, such as 'now four' or 'and five'", v, after("go to workspace 3", "Switched to workspace 3.")),
  lambda s: ("switch_workspace", {"target": "next"}, "to go one workspace further, saying as little as possible", None, after("next workspace", "Next workspace.")),
  lambda s: ("adjust_audio", {"action": "up"}, "the volume a little louder again, saying as little as possible, such as 'more'", None, after("turn it up", "Turned volume up.")),
  lambda s: ("adjust_audio", {"action": "down"}, "the volume lower again because it became too loud, saying as little as possible", None, after("turn it up", "Turned volume up.")),
  lambda s: ("adjust_audio", {"action": "set", "value": (v := number(1, 20) * 5)}, "it at {} instead, saying as little as possible", v, after("set the volume to 33 percent", "Volume set to 33 percent.")),
  lambda s: ("adjust_display", {"action": "up"}, "the screen a little brighter still, saying as little as possible", None, after("make the screen brighter", "Turned brightness up.")),
  lambda s: ("adjust_display", {"action": "down"}, "the screen a little darker still, saying as little as possible", None, after("dim the screen", "Turned brightness down.")),
  lambda s: ("media_control", {"action": "next"}, "yet another song, saying as little as possible", None, after("next song", "Skipped to the next track.")),
  lambda s: ("set_theme", {"theme": "next_background"}, "yet another wallpaper, saying as little as possible", None, after("next wallpaper", "Switching background.")),
  lambda s: ("open_app", {"name": (v := slot("app", s))}, "{} opened too, saying as little as possible, such as 'and Slack as well'", v, after("open the terminal", "Opening terminal.")),
  lambda s: ("set_theme", {"theme": (v := slot("theme", s))}, "to try the theme {} instead, saying as little as possible", v, after("switch to the Nord theme", "Switching theme to nord.")),
  *[lambda s, talk=talk: ("escalate", {"target": "local"}, "to go on with this conversation: more detail, a reason, a doubt, or a related question using words like he, it, that or there", None, after(*talk)) for talk in (
    ("who runs Shopify", "Tobi Lütke is the CEO of Shopify."), ("why is the sky blue", "Air scatters blue light more than red, so blue reaches you from every direction."),
    ("what should I cook tonight", "How about a mushroom risotto? It takes about half an hour."), ("tell me about Rome", "Rome was founded in 753 BC by legend, and grew from a town into an empire."),
    ("I had a rough day", "I'm sorry to hear that. Do you want to talk about it?"))],
  *[lambda s, talk=talk: ("escalate", {"target": "agent"}, "the assistant to go on with this work: the next step, a correction, or the same for something else", None, after(*talk)) for talk in (
    ("fix the failing test", "I fixed the date parsing and the test passes now."), ("check my email", "You have three new emails. One is from Anna about the invoice."),
    ("clean up my downloads folder", "I moved 42 files into folders by type."), ("open a pull request with this", "The pull request is open and the checks are running."))],
]
# What the first model got wrong.
MISSED = [
  ("switch_workspace", {"target": "next"}, "to go one workspace over to the right, saying right, along, over or the following one, and no number"),
  ("switch_workspace", {"target": "previous"}, "to go one workspace over to the left, or back to the one they came from, and no number"),
  *[("switch_workspace", {"target": target}, wish, None, after(f"go to workspace {number}", f"Switched to workspace {number}."))
    for number in (2, 5, 8) for target, wish in (("next", "the one after that, saying as little as possible, with no number, such as 'and the following one'"), ("previous", "the one before that, saying as little as possible, with no number"))],
  ("adjust_display", {"action": "down"}, "the screen dimmer, and they only complain: it's too bright, it hurts their eyes, it glares"),
  ("adjust_display", {"action": "up"}, "the screen brighter, and they only complain: it's too dark, they can hardly see it"),
  ("adjust_audio", {"action": "down"}, "the sound lower, and they only complain that it's too loud"),
  ("adjust_audio", {"action": "up"}, "the sound louder, and they only complain that they can't hear it"),
  ("escalate", {"target": "local"}, "to say what they think of the song, film or game that is on: that they like it, hate it or remember it from somewhere"),
  ("escalate", {"target": "local"}, "to wonder aloud whether they already did something, such as locking, closing, saving, sending or turning off something, asking for nothing to be done"),
  ("escalate", {"target": "local"}, "to say what they did themselves with their computer, house or car: closed, locked, opened, muted, paused, recorded"),
  *[("escalate", {"target": "local"}, "to doubt or question that answer in very few words, such as 'really?'", None, after(*talk)) for talk in (
    ("how far away is the moon", "About 384,000 kilometers."), ("who painted the Mona Lisa", "Leonardo da Vinci painted it in the early 1500s."), ("is it safe to eat raw eggs", "Mostly, but there is a small risk of salmonella."))],
]
STYLES = [
  "very short, two to four words", "a plain command", "a polite question starting with can you, could you or would you",
  "casual, the way you'd ask a friend", "with a filler or false start such as um, uh, so, okay, or wait", "indirect: they say what bothers them or what they'd like",
  "as a speech recognizer writes it: no capitals, no punctuation, perhaps a wrongly heard small word", "a full sentence with a reason or some context in it",
  "with unusual but natural wording few would think of", "starting with Omi, hey Omi, please, or now",
]
CHECK_STYLES = ["the way an older person who isn't used to computers says it", "the way a hurried programmer says it", "the way someone whose first language isn't English says it"]

def ask(prompt, temperature):
  body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": temperature, "max_tokens": 1500,
          "chat_template_kwargs": {"enable_thinking": False}}
  request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
  with urllib.request.urlopen(request, timeout=120) as response:
    text = json.load(response)["choices"][0]["message"]["content"]
  return json.loads(re.search(r"\[.*\]", text, re.S).group(0))

def written(wish, style, count, before=None):
  said = f"The user just said: {before[0]['content']}\nThe assistant answered: {before[1]['content']}\n" if before else ""
  prompt = (said + f"People talk out loud to a voice assistant on their Linux desktop. Write {count} different things people say when they want {wish}.\n"
            f"Style: {style}.\nVary the verbs, the word order and the length. Each must {"say what comes next in that conversation" if before else "make clear by itself what they want"}, and nothing else. English only. "
            "Answer with nothing but a JSON array of strings.")
  phrases = [phrase.strip() for phrase in ask(prompt, 0.9) if isinstance(phrase, str) and 1 < len(phrase.strip()) < 240]
  numbered = "\n".join(f"{number}. {phrase}" for number, phrase in enumerate(phrases, 1))
  wrong = ask(said + f"Someone wants {wish}. Which of these would NOT get them exactly that, because they mean something else, ask for something more, or are too vague to tell?\n"
              f"{numbered}\nAnswer with nothing but a JSON array of their numbers, [] if all are fine.", 0)
  return [phrase for number, phrase in enumerate(phrases, 1) if number not in wrong]

def says(phrase, value):
  words = lambda text: re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()
  return f" {words(value)} " in f" {words(phrase)} "

NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
def spoken(number):
  if number < 20:
    return NUMBERS[number]
  return "one hundred" if number == 100 else TENS[number // 10] + ("" if number % 10 == 0 else " " + NUMBERS[number % 10])

def rows(job):
  (tool, args, wish, value, *before), style = job
  before = before[0] if before else None
  try:
    phrases = written(wish.format(value) if value is not None else wish, style, 10, before)
  except Exception:
    return []
  out = []
  for phrase in phrases:
    given = args
    if value is not None and not says(phrase, value):
      if not isinstance(value, int) or not says(phrase, spoken(value)):
        continue
    if tool == "see_screen":
      given = {"question": phrase}
    out.append({"text": phrase, "tool": tool, "args": given, **({"before": before} if before else {})})
  return out

# Many more names than the phrases were written with, so that the model learns to copy what it hears rather than know a few by heart.
MANY = {
  "app": ("names of desktop programs, web apps or games people open on a Linux computer", "well-known open source programs|developer tools|games|music, photo and video programs|office and note-taking programs|web apps and online services|chat and social apps|small system utilities|short made-up names a new app could have|generic names such as image viewer, music player or password manager"),
  "url": ("website addresses such as example.com, without https", "news|shopping|programming|travel|sport|universities and government|blogs|companies|streaming|country domains such as .de, .dk and .co.uk"),
  "query": ("things people search the web for, two to seven words each, as they would say them", "cooking|programming|music|sport|travel|health|shopping|history|repairs at home|video tutorials|open source projects|local services"),
  "theme": ("names a desktop color theme could have, one to three words", "nature|cities|colors|food and drink|night and space|retro computers|art|weather"),
  "text": ("short texts someone dictates into a document or chat, one to twelve words", "messages to friends|work messages|shell commands|notes to self|addresses and names|beginnings of letters|shopping|answers in a chat"),
  "label": ("one to three words for what a timer is for, such as pasta or the laundry", "cooking|baking|chores|work|sport|children|drinks|breaks"),
}
def many(job):
  what, topic = job
  try:
    return [value.strip() for value in ask(f"List 40 {what}. Topic: {topic}. Make them varied. Answer with nothing but a JSON array of strings.", 0.9) if isinstance(value, str) and "|" not in value]
  except Exception:
    return []

if __name__ == "__main__":
  if sys.argv[1] == "names":
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
      found = {name: sorted({value for part in pool.map(many, [(what, topic) for topic in topics.split("|") * 2]) for value in part}
                            - set(SLOTS[name][-HELD_BACK[name]:])) for name, (what, topics) in MANY.items()}
    json.dump(found, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
    print({name: len(values) for name, values in found.items()})
    sys.exit()
  split, path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
  random.seed({"train": 1, "check": 2, "missed": 3}[split])
  styles, jobs = STYLES if split == "train" else CHECK_STYLES, []
  if split == "missed":
    jobs = [((*job, None)[:4] + job[4:], style) for job in MISSED for style in STYLES] * rounds
  for _ in range(rounds if split != "missed" else 0):
    for style in styles:
      jobs += [((tool, args, wish, None), style) for tool, args, wish in FIXED + SEEN]
      jobs += [((tool, args, wish, None), style) for tool, args, wish in ASKED * 2]
      jobs += [(("quick_reply", {"text": reply}, wish, None), style) for reply, wish in GREETED]
      jobs += [(make(split), style) for make in FILLED * 3 + FOLLOWED]
  seen = set()
  with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("AT_ONCE", 12))) as pool, open(path, "w") as out:
    for done, found in enumerate(pool.map(rows, jobs), 1):
      for row in found:
        if (key := re.sub(r"\W+", " ", row["text"].lower() + str(row.get("before", ""))).strip()) not in seen:
          seen.add(key)
          out.write(json.dumps(row, ensure_ascii=False) + "\n")
      if done % 50 == 0:
        out.flush()
        print(f"{done}/{len(jobs)} asked, {len(seen)} phrases", flush=True)

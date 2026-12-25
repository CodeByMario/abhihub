<a id="top"></a>
<p align="center"><img src="static/images/logo.png" alt="AbhiHub logo" width="96"></p>
<p align="center"><img src="assets/readme/hero.svg" alt="AbhiHub. Study smarter. Pass with confidence." width="100%"></p>
<p align="center">
<a href="https://abhihub.edu.eu.org"><img src="assets/readme/btn-open.svg" alt="Open AbhiHub" width="180"></a>&nbsp;&nbsp;
<a href="#start"><img src="assets/readme/btn-start.svg" alt="Get started" width="160"></a>
</p>
<p align="center"><b>Web app:</b> <a href="https://abhihub.edu.eu.org">abhihub.edu.eu.org</a></p>
<p align="center"><a href="#features">Features</a> &nbsp;·&nbsp; <a href="#earn">Earn</a> &nbsp;·&nbsp; <a href="#install">Install</a> &nbsp;·&nbsp; <a href="#developers">Developers</a></p>

AbhiHub helps college students find question papers and notes, prepare for exams and plan their time. Contributors can share their work and earn from it.

> **Beta:** this README describes the `beta-version` branch. Some features are still unfinished (see [Known limitations](#known-limitations)).

<p align="right"><a href="#top">↑ Back to top</a></p>

<a id="start"></a>
<img src="assets/readme/h-start.svg" alt="Get started" width="100%">

1. Open [abhihub.edu.eu.org](https://abhihub.edu.eu.org) and sign in.
2. Choose your goal and follow the short tour. You can replay it later.
3. Search by subject, code or topic. Press <kbd>/</kbd> to jump to search.
4. Filter by semester, type, and free or paid.
5. Open a file to read it, bookmark it or share it.

College not listed? Join its waitlist and invite classmates.

<p align="center"><img src="screenshots/p_screenshot_3.png" alt="Search results with type filters and free or paid labels" width="320"></p>

<p align="right"><a href="#top">↑ Back to top</a></p>

<a id="features"></a>
<img src="assets/readme/h-features.svg" alt="Features" width="100%">

<img src="assets/readme/bento.svg" alt="Library, Study Kit, Planner and Tarika AI" width="100%">

Select a section to open it.

<details open>
<summary><b>Study</b></summary>
<br>

| Feature | What you can do |
|---|---|
| Library | Question papers, notes, practicals, syllabus and premium files |
| PDF reader | Zoom, full screen and solution sheets |
| Study Kit | Compare documents side by side, watch YouTube lessons, save and share the kit. Needs premium or an upload to unlock |
| Focus tools | 25-minute timer, topic checklist and pinned notes |
| History and bookmarks | Pick up where you stopped |

</details>

<details>
<summary><b>Plan</b></summary>
<br>

- View exam and class timetables, with a calendar view (beta).
- Export exams to your phone or desktop calendar.
- Build a study plan from your exam date, topics and daily hours.
- Add, verify or report timetable entries with classmates.

</details>

<details>
<summary><b>Tarika, the AI helper</b></summary>
<br>

- Search the library, open files and make study plans by chat.
- Take 5-question quizzes and read AI-drafted solutions.
- Try a practice exam. It asks for camera and microphone access and checks focus.
- Use your own AI key if you prefer.

> AI answers can be wrong. Check them against your textbook or teacher, and report mistakes.

</details>

<details>
<summary><b>Community</b></summary>
<br>

- **Notes in Demand:** request material, upvote requests or fulfil them.
- **MemoryWall:** friends sign with words, emoji and a signature.
- **Leaderboard and XP:** recognises people who help.
- **Break time:** Snake and Flappy Bird.

</details>

## How access works

```mermaid
flowchart LR
    A([You want a file]) --> B{Free file?}
    B -- Yes --> Q[Free queue if busy<br/>shorter with ads or referrals] --> R([Read])
    B -- Paid --> P[Premium, single purchase<br/>or coupon] --> R
```

You can also pay to skip the queue. Some features can be unlocked by uploading material.

<p align="right"><a href="#top">↑ Back to top</a></p>

<a id="earn"></a>
<img src="assets/readme/h-earn.svg" alt="Share and earn" width="100%">

| Step | What happens |
|---|---|
| 1. Upload | Add a file or camera scan. AI fills in details and checks for duplicates |
| 2. Review | Track whether your upload is approved |
| 3. Manage | Set a price, share or unlist it |
| 4. Earn | Follow sales in your wallet, verify your identity and withdraw |

Earnings depend on sales and are not guaranteed. Upload only material you have the right to share. You can also create a public channel with your handle, bio, links and YouTube imports.

**Teachers** can check timetables by section. **Ambassadors** get an onboarding kit with a shareable link.

<p align="right"><a href="#top">↑ Back to top</a></p>

<a id="install"></a>
<img src="assets/readme/h-install.svg" alt="Install it like an app" width="100%">

| Device | How |
|---|---|
| Android | Open [abhihub.edu.eu.org](https://abhihub.edu.eu.org), then browser menu → **Install app** or **Add to Home screen** |
| iPhone / iPad | Safari → Share → **Add to Home Screen** |
| Windows, Mac, Linux, ChromeOS | Install icon in a supporting browser's address bar |

Pages you have visited may reopen offline, but do not rely on this during an exam. Download or print what you need where the file allows it.

## Your account and data

Use privacy switches to control your profile, choose which name and badges show, or delete your account from Settings. Report a wrong or unsafe file from its page.

## Known limitations

- Push notifications do not appear yet.
- Sharing a file into AbhiHub, or opening a file with it, does not work yet.
- Peer chat and Store Room are unavailable, although some menus still link to them.
- "Open Tarika AI" in Settings goes to the home page.
- Hindi and Marathi can be selected, but the screens are not translated.
- Dark mode, free trials and the Ultra plan are not available.
- Document comments, channel follow and donations have no working screen.

Found a bug? Use **Report a bug** in the app, or check the public bug list and roadmap.

<p align="right"><a href="#top">↑ Back to top</a></p>

<a id="developers"></a>
<img src="assets/readme/h-dev.svg" alt="Run it yourself" width="100%">

You need Python 3.12, Node.js (only to rebuild CSS and JS), a Supabase project with an `abhihub` schema, and storage credentials.

```bash
git clone -b beta-version https://github.com/CodeByMario/abhihub.git
cd abhihub
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                    # http://localhost:5000
```

Create a `.env` file first. Never commit it.

```ini
SUPABASE_URL=
SUPABASE_KEY=
SECRET_KEY=                      # at least 32 random characters
FIREBASE_SERVICE_ACCOUNT_JSON=   # file storage
FIREBASE_STORAGE_BUCKET=
# Optional
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
GEMINI_API_KEY=
VAPID_PUBLIC_KEY=
VAPID_PRIVATE_KEY=
```

```bash
npm install && npm run build:css && npm run build:js   # rebuild assets
pytest                                                 # run tests (pip install pytest)
```

**Built with:** Flask, Supabase, Firebase Storage, Cloudinary, Razorpay, Tailwind CSS and PDF.js.

---

<p align="center">
<img src="static/images/logo.png" alt="AbhiHub" width="80"><br>
<b>Find it. Study it. Share it.</b><br>
<a href="https://abhihub.edu.eu.org">Open AbhiHub</a> · <a href="#top">Back to top</a>
</p>

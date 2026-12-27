# Vlogs

The website https://buildingchainsapp-hub.github.io/vlogs/ : one album for Jake and one for Max, with the newest 7 public videos of each.

- `site/` is the page. `job/build.py` makes the videos and the list for it. `.github/workflows/website.yml` runs that.
- Nothing goes online by itself. Each person sends their own list with a tap. The job looks for a new list every 15 minutes.
- Two secrets hold the links of the two lists: `SHEET_JAKE` and `SHEET_MAX`. An album without its secret stays empty.
- If one list can't be read, that album stays as it was, the other one is still updated, and the run is marked as failed.
- Settings, Pages, Source must stay on "GitHub Actions". With "Deploy from a branch", this text replaces the website.
- To start it by hand: Actions, Website, Run workflow.
- This repository is public. Never add videos, lists, links to the lists or notes to it. Finished videos go straight to GitHub Pages and never enter the history.

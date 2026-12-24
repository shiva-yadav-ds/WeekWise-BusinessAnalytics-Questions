# WeekWise-BusinessAnalytics

## Topic filter and question analysis

The reader has a "Filter questions by" menu. *Default* shows the weekly PDF as it is. *Topic-wise* shows the same questions grouped by topic, and one topic can be picked. *Question Analysis* (under Week-12 in the sidebar) counts the questions by week and topic. Direct links: `index.html?week=4&view=topics&topic=regression-significance` and `index.html?view=analysis&week=4`.

`source/topics.json` holds the topic list and, for every question, a stable id (its paper and question number), one main topic and optional further topics (`also`). A question is matched by a fingerprint of its text. Questions that share a passage (a text with tables or figures) each have their own topic. Under a topic the passage is printed once and complete, directly above its questions of that topic, and every question is counted once. A question that asks about "the previous question" of another topic names it in `needs`: that question is shown again above it, but not counted again.

Topics stand in learning order, not by count or name: what a topic builds on comes before it. `learningOrder` of a topic gives its place in each week, and the check stops when a week is not numbered 1, 2, 3, …. The topic menu, *All Topics* and the count tables of the analysis follow it; the charts there rank by count.

The weekly PDFs are mostly pictures of tables and figures, so the topic-wise pages are stored without them. A `.tail` file in `output/pdf/topics/` holds the pages in topic order and uses the pictures inside the weekly PDF. The reader joins the two, also for *Download*. Whenever a weekly PDF changes, build the topics again.

After changing a question or a topic, run:

```sh
python3 scripts/build-topics.py --check   # every question has its topic?
python3 scripts/build-topics.py           # build (needs xelatex, poppler and the Python package pypdf)
```

The LaTeX source is not in this repository because its pictures are as large as the PDFs; `BA_SOURCE` names its folder (default `../.ba-audit`). A new or edited question makes the check stop and print its week, exam and fingerprint: add or update its entry in `source/topics.json`. The build writes `output/pdf/topics/` and `data/topics.json`, which both the filter and the analysis read, so no count is stored anywhere else. The weekly PDFs are never changed.

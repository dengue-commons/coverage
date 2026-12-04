# Frozen snapshots

The page serves `data/panel.json`, which is refreshed every Monday. This folder keeps the states
the manuscript was written against, so a figure in the paper can be opened on the page it came from
after the live data has moved on.

`2026-10-07/` is the cut of the manuscript: Pathoplexus dataVersion 1791217786, WHO cases accessed
8 October 2026. To see the panel exactly as it stood then, copy the two files over the live ones in
a working copy and serve it locally:

    cp data/frozen/2026-10-07/*.json data/
    python3 -m http.server 8000      # then open http://localhost:8000/
    git checkout -- data/            # put the live data back

Do not commit the copy: it would publish the frozen state as if it were current. The same state is
also reachable from the history, `git show 56bc6ad:data/panel.json`, and the tag for it is
`paper-cutoff-2026-10-07`.

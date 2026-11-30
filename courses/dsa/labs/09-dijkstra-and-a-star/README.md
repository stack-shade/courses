---
title: "Dijkstra and A*"
slug: "09-dijkstra-and-a-star"
number: 9
afterLesson: "23-shortest-paths"
summary: "Find shortest paths on a weighted grid with Dijkstra and A*, and count how many nodes each one explores."
estimatedMinutes: 30
status: "review"
---

## Goal

When steps have different costs, BFS no longer finds the cheapest path. Dijkstra's algorithm does. It keeps a priority queue ordered by distance from the start and always settles the cheapest unsettled cell next. It spreads out in every direction, because it has no idea where the goal is.

A* uses the same loop with one change. It orders the queue by `distance so far + h(cell)`, where `h` is a guess of the remaining cost. If the guess never overestimates (an **admissible** heuristic), A* still returns the cheapest path, and it usually settles far fewer cells. With `h = 0`, A* is exactly Dijkstra.

In this lab you run both on the same weighted grid, print the cells each one settled, and then break the two assumptions they depend on: an admissible heuristic and no negative edges.

It follows [Shortest paths](../../lessons/23-shortest-paths/index.md).

```mermaid
flowchart TD
    A["Push start with priority h(start)"] --> B["Pop lowest priority"]
    B --> C{"Already settled?"}
    C -->|"yes"| B
    C -->|"no"| D{"Goal?"}
    D -->|"yes"| E["Done: cost is final"]
    D -->|"no"| F["For each neighbour: if cheaper, push d + w + h"]
    F --> B
```

| Heuristic `h` | Admissible here? | Result |
|---|---|---|
| 0 | yes | Dijkstra: optimal, explores the most |
| Manhattan distance | yes (every step costs at least 1) | optimal, explores less |
| Straight-line distance | yes (never more than Manhattan) | optimal, explores a little more than Manhattan |
| 3 × Manhattan | no | fast, may return a more expensive path |

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/09-dijkstra-and-a-star
python3 paths.py --test
```

Expected output:

```text
self-test passed: 120 random grids; Dijkstra and A* (manhattan, euclid) costs equal Bellman-Ford; inflated A* paths are valid and never cheaper
```

The brute force is Bellman-Ford: relax every edge in the graph, over and over, until no distance changes. It is O(V × E) and does not care about search order, so it is a good referee. For 120 random grids the test checks that Dijkstra and both admissible A* versions return exactly the Bellman-Ford cost, and that each returned path really costs what the search claims.

The grid is seeded (`--seed 8`). Entering a cell costs its digit, 1 to 9, and `#` is a wall. By default 85% of open cells cost 1.

## Steps

1. **Run both searches on the default grid.** Start is the middle of the left edge, goal the middle of the right edge.

   ```bash
   python3 paths.py
   ```

   Expected output (real run). The first block is the raw grid. In the other two, `*` is the path and `.` is a cell the search settled. Digits that are still visible were never settled.

   ```text
   grid 15x30, 383 open cells, seed 8. Entering a cell costs its digit.

   grid                              Dijkstra                          A* manhattan
   141##111#1118#1#11811#111##1#5    ...##...#....#.#.....#...##1#5    141##111#1118#1#11811#111##1#5
   1##91#111111111111111111111516    .##..#.....................516    1##91#111111111111111111111516
   1111141#2111#1111111111###1111    .......#....#..........###.111    1111141#2111#1111111111###1111
   13171111211#1419#11111#1111#81    ...........#....#.....#.111#81    13171111211#1419#11111#1111#81
   1###1#171151111111#18111711111    .###.#............#.8...71.111    1###1#171151111111#18111711111
   13116111711111111#111#11111181    .................#...#......81    .3..6...711111111#111#11111181
   111111111###111#211#113#131#41    .........###...#...#...#...#41    .........###111#211#113#131#41
   1111111111#1111111#1111##11111    S********.#.......#....##****G    S********.#.......#....##****G
   9#1##1111#11111111111111111411    .#.##...*#****************.411    9#.##...*#****************.411
   1111111#111#1111#2#11#8117277#    .......#***#....#.#..#8..7.77#    11.....#***#1111#2#11#8117277#
   1#1111811##17#7111#1#11111111#    .#.......##..#....#.#.......1#    1#1111811##17#7111#1#11111111#
   911111111111#1#1111152#1112111    ............#1#.......#...2111    911111111111#1#1111152#1112111
   #111121111881#111181111##11111    #............#.........##.1111    #111121111881#111181111##11111
   1111111111111111#1197111111111    ................#..97....11111    1111111111111111#1197111111111
   11111114111#111#191#1112171111    ...........#...#19.#...2171111    11111114111#111#191#1112171111

   search                  path cost   path len  cells settled     pushes
   ---------------------- ---------- ---------- -------------- ----------
   Dijkstra                       33         33      327 (85%)        352
   A* manhattan                   33         33       71 (19%)        110
   ```

   Both return a path of cost 33 (the same path here). Dijkstra settled 327 cells, almost the whole grid, in a growing blob around S. A* settled 71, in a narrow band along the route. The only cells A* left untouched are cells that could not possibly lie on a cheaper path, given the heuristic.

   Notice that Dijkstra also left some digits untouched, mostly near the right edge and behind expensive cells. It stops as soon as G is settled at cost 33, so any cell it could only reach at a higher total cost is never settled.

2. **Swap the heuristic.**

   ```bash
   python3 paths.py --heuristic euclid --no-draw
   python3 paths.py --heuristic zero --no-draw
   ```

   Expected output (real run, tables only):

   ```text
   Dijkstra                       33         33      327 (85%)        352
   A* euclid                      33         33       78 (20%)        118

   Dijkstra                       33         33      327 (85%)        352
   A* zero                        33         33      327 (85%)        352
   ```

   Straight-line distance is admissible but smaller than Manhattan distance on a 4-direction grid, so it guides less and A* settles 78 cells instead of 71. With `h = 0` the numbers match Dijkstra exactly, because it is the same algorithm. Rule of thumb: the closer an admissible `h` gets to the true remaining cost, the fewer cells A* explores.

3. **Scale up.**

   ```bash
   python3 paths.py --rows 41 --cols 101 --no-draw
   ```

   Expected output (real run):

   ```text
   grid 41x101, 3504 open cells, seed 8. Entering a cell costs its digit.

   search                  path cost   path len  cells settled     pushes
   ---------------------- ---------- ---------- -------------- ----------
   Dijkstra                      129        124    3,425 (98%)      3,465
   A* manhattan                  129        124    1,474 (42%)      1,722
   ```

   A* still settles less than half as many cells. How much it saves depends on the map: open terrain with cheap cells is its best case.

## Break it

1. **Weaken the heuristic with expensive terrain.** Make most cells cost 2 to 9 while the heuristic still assumes 1 per step.

   ```bash
   python3 paths.py --cheap 0.1 --no-draw
   ```

   Expected output (real run):

   ```text
   grid 15x30, 387 open cells, seed 8. Entering a cell costs its digit.

   search                  path cost   path len  cells settled     pushes
   ---------------------- ---------- ---------- -------------- ----------
   Dijkstra                      138         35      358 (93%)        367
   A* manhattan                  138         35      344 (89%)        378
   ```

   The path is 35 steps long but costs 138, so Manhattan distance (35) underestimates the remaining cost by about 4×. A* is still correct, but it explores almost as much as Dijkstra. An admissible heuristic that is too weak buys you nothing.

2. **Inflate the heuristic.** Multiply Manhattan distance by 3. Now it can overestimate, so it is no longer admissible.

   ```bash
   python3 paths.py --heuristic inflated --weight 3 --cheap 0.5
   ```

   Expected output (real run, table only; the maps show A* hugging a straight line):

   ```text
   search                  path cost   path len  cells settled     pushes
   ---------------------- ---------- ---------- -------------- ----------
   Dijkstra                       77         43      373 (97%)        383
   A* inflated x3                 90         37      137 (36%)        231

   A* returned a path 13 more expensive than optimal (17% worse).
   ```

   The inflated search rushes towards the goal and takes a shorter path through expensive cells. It settled a third as many cells, and its answer is 17% worse. This trade (weighted A*) is sometimes chosen on purpose, for example in games where "good enough, now" beats "optimal, later". It is a bug when you expected the cheapest path.

3. **Give Dijkstra a negative edge.**

   ```bash
   python3 paths.py --negative
   ```

   Expected output (real run):

   ```text
   Graph: S->A 2, S->B 5, B->A -4, A->T 3.  True cheapest S->T: S->B->A->T = 5 - 4 + 3 = 4
     settled B at 5; edge B->A (-4) would give 1, but A is already final
     settle order: S A B T
     Dijkstra says dist(T) = 5   (wrong: the answer is 4)
     Bellman-Ford says dist(T) = 4
   ```

   Dijkstra treats a settled node as final. That is safe only if no later edge can make a path cheaper, which holds when all weights are ≥ 0. Here A was settled at cost 2, and then the edge B → A with weight −4 offered cost 1. With negative weights, use Bellman-Ford.

## Questions

1. Why is Manhattan distance admissible on this grid, and why would it stop being admissible if some cells cost 0.5?
2. In step 1, A* settled 71 cells. Give a rule for which cells an admissible A* must settle, whatever the tie-breaking.
3. The search pushes a cell again whenever it finds a cheaper route, and skips stale copies when they pop. What is the alternative, and why do most implementations with `heapq` prefer this one?
4. A navigation app has road lengths in metres and speeds of up to 130 km/h. What admissible heuristic for travel **time** could it use?
5. Break it 3 has one negative edge but no negative cycle. What does Bellman-Ford report when there is a negative cycle, and why does "shortest path" stop making sense?

## Solution notes

1. Each step moves one row or column and costs at least 1, so reaching the goal needs at least Manhattan-distance steps and at least that much cost. If a cell could cost 0.5, a path could cost less than its step count, and Manhattan distance could overestimate. Scale it by the minimum step cost (0.5) to fix that.
2. Every cell whose `g + h` is below the optimal path cost C must be settled, because A* cannot rule it out before then. Cells with `g + h > C` are never settled. Cells with exactly C depend on tie-breaking.
3. A "decrease-key" operation that updates the cell's entry in place. `heapq` has no decrease-key, and lazy deletion (push a new copy, skip stale ones) is simpler and fast in practice. The heap can hold up to E entries instead of V, which costs only a constant factor in log time.
4. Straight-line distance divided by the top speed: no route can be faster than driving the straight line at 130 km/h. It is admissible but weak on slow roads, which is why real routers precompute stronger bounds.
5. It finds that the V-th round of relaxation still improves some distance, and reports a negative cycle. Going around the cycle again always lowers the cost, so no cheapest path exists.

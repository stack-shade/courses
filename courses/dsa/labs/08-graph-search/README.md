---
title: "Graph search on a grid"
slug: "08-graph-search"
number: 8
afterLesson: "21-graphs-bfs-and-dfs"
summary: "Run BFS and DFS on a text maze, print the explored cells and compare paths and visit counts."
estimatedMinutes: 30
status: "review"
---

## Goal

A grid maze is a graph. Each open cell is a vertex, and each pair of open neighbouring cells is an edge. Breadth-first search (BFS) and depth-first search (DFS) both find a path from S to G. They differ in **which cell they explore next**:

- BFS takes the oldest cell from a queue. It explores in rings of equal distance, so the first time it reaches G it has a shortest path (counted in steps).
- DFS takes the newest cell from a stack. It follows one corridor as far as it goes, then backs up. It finds **a** path, not necessarily a short one.

In this lab you print both searches side by side on three kinds of maze, count what each one visits, and then break two implementation details that matter in practice.

It follows [Graphs: BFS and DFS](../../lessons/21-graphs-bfs-and-dfs/index.md).

```mermaid
flowchart LR
    A["Frontier: start cell"] --> B["Take next cell"]
    B --> C{"Goal?"}
    C -->|"yes"| D["Rebuild path from prev links"]
    C -->|"no"| E["Add unseen neighbours"]
    E --> B
```

| | BFS | DFS |
|---|---|---|
| Frontier | queue (first in, first out) | stack (last in, first out) |
| Path found | shortest in steps | any path |
| Frontier size | wide: one ring of the search | deep: one branch plus siblings |
| Typical use | fewest moves, levels, nearest item | reachability, cycles, topological order |

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/08-graph-search
python3 maze.py --test
```

Expected output:

```text
self-test passed: 150 random mazes and grids; BFS path lengths equal brute-force relaxed distances, DFS paths are valid and never shorter
```

The brute force does not search at all. It sets every distance to infinity, the start to 0, and repeatedly lowers any cell's distance to "neighbour + 1" until nothing changes. That is slow but obviously correct. The test checks every BFS path length against it, checks that each path is a chain of open neighbouring cells, and checks that DFS never claims a shorter path than BFS.

Mazes come from a seeded random generator (`--seed 21`), so you get the same mazes as below.

## Steps

1. **Search a maze with loops.** The default maze is "braided": a perfect maze with 15% of its inner walls knocked out, so there are several routes.

   ```bash
   python3 maze.py
   ```

   Expected output (real run). `*` is the path, `.` is a cell the search explored that is not on the path, and a blank is a cell it never touched.

   ```text
   maze: kind=braided size=17x33 open cells=269 seed=21

   BFS                                  DFS
   #################################    #################################
   #S****#***************#......***#    #S****#            ***#      ***#
   ###.#*#*###########.#*#######*#*#    ###.#*# ###########*#*#######*#*#
   #...#***#...........#*********#*#    #...#***#      *****#*********#*#
   #.#.#.#.#.###.#.###############*#    #.#.#.#*# ### #*###############*#
   #.#...............#.#*******#***#    #.#....*********..# #*******#***#
   #.#.###.#.#######.#.#*#####*#*###    #.#.###.#.#######.# #*#####*#*###
   #.#.#...........#.#.#*****#*#*#.#    #.#.#...........#.# #*****#*#*# #
   #.#.#.#########.#.#.#####*#*#*#.#    #.#.#.#########.#.# #####*#*#*# #
   #...#...#...#.....#.....#*#*#*..#    #...#...#...#.....#     #*#*#***#
   ###.#.#.#.#.#######.#####*#*#*#.#    ###.#.#.#.#.####### #####*#*# #*#
   #...#.#...#...#.......#***#***..#    #...#.#...#...#       #***#*****#
   #.#######.###.#.#.###.#*#########    #.#######.###.# # ### #*#########
   #.......#...#.#.#...#***#*******#    #.......#...#.# #   #***#*******#
   #######.#.#.#.#.###.#*###*#####*#    #######.#.#.#.# ### #*###*#####*#
   #.............#......*****#    G#    #.............#      *****#    G#
   #################################    #################################

   search            path length  cells visited  peak frontier     pushes
   ---------------- ------------ -------------- -------------- ----------
   BFS                        96            265              9        265
   DFS                       104            203             20        222
   ```

   BFS explored almost every open cell (265 of 269) before reaching G, because G is one of the farthest cells from S. Its path is 96 steps, the shortest possible. DFS visited fewer cells but its path is 104 steps: it kept the first route it found, which is 8 steps longer. Neither search is "faster" in general. BFS pays in visits for a guarantee about the path.

2. **Search a perfect maze.** A perfect maze has exactly one path between any two cells.

   ```bash
   python3 maze.py --kind perfect --rows 6 --cols 12
   ```

   Expected output (real run):

   ```text
   maze: kind=perfect size=13x25 open cells=143 seed=21

   BFS                          DFS
   #########################    #########################
   #S**#..***#*************#    #S**#  ***#*************#
   ###*#.#*#*#*###########*#    ###*# #*#*#*###########*#
   #***#.#*#***#         #*#    #***# #*#***#         #*#
   #*#####*##### #########*#    #*#####*##### #########*#
   #*#..***#       #*******#    #*#  ***#       #*******#
   #*#.#*#.##### # #*#######    #*# #*#.##### # #*#######
   #*#.#*#.#***# # #*****# #    #*# #*#.#***# # #*****# #
   #*###*###*#*# # #####*#.#    #*###*###*#*# # #####*# #
   #***#*****#*# #     #***#    #***#*****#*# #     #***#
   ###*#######*# # #######*#    ###*#######*# # #######*#
   #..*********# #        G#    #  *********# #        G#
   #########################    #########################

   search            path length  cells visited  peak frontier     pushes
   ---------------- ------------ -------------- -------------- ----------
   BFS                        88            102              3        103
   DFS                        88             91              5         95
   ```

   With only one route, both searches must return the same 88-step path. What differs is the waste: the dead ends each one explored on the way. The BFS frontier never held more than 3 cells, because a maze of corridors has very few cells at any one distance.

3. **Search an open room.** Now there are thousands of equally short paths, and BFS spreads out in every direction.

   ```bash
   python3 maze.py --kind open --rows 10 --cols 24 --density 0.2
   ```

   Expected output (real run):

   ```text
   maze: kind=open size=10x24 open cells=195 seed=21

   BFS                         DFS
   S*********#..#...#....#.    S*********#  #...#....#.
   .#..#.#..***##..........     #  # #  ***##..........
   #..........*##..........    #          *##..........
   ##.....##..***********..    ##     ##  ***********..
   .##....#...##........*#.     ##    #   ##        *#.
   ...........#..#......*.#               #  #      *.#
   ###.#..#....##...#...*#.    ### #  #    ##   #   *#
   #.#....#.......#.....***    # #    #       #     ***
   #.....###....#......#..*    #     ###    #      #  *
   ........#..............G            #              G

   search            path length  cells visited  peak frontier     pushes
   ---------------- ------------ -------------- -------------- ----------
   BFS                        32            195             12        195
   DFS                       32             65             47        116
   ```

   This time DFS got lucky. It tries right, down, left, up in that order, and G is down and to the right, so its first dive heads straight there. If G were in the bottom-left corner, the same order would send DFS along the top of the room first, and it could wander across most of it before it turned back. BFS visits all 195 cells regardless: it does not know where G is. Lab 9 adds a heuristic that does.

## Break it

1. **Mark cells as visited when you pop them, not when you push them.** It looks harmless: the search still checks `done` before it expands a cell.

   ```bash
   python3 maze.py --kind open --rows 60 --cols 60 --mark-on-pop --no-draw
   ```

   Expected output (real run):

   ```text
   maze: kind=open size=60x60 open cells=3600 seed=21

   search            path length  cells visited  peak frontier     pushes
   ---------------- ------------ -------------- -------------- ----------
   BFS                       118          3,600             60      3,600
   BFS mark-on-pop           118          3,600            119      7,081
   DFS                       118            119            118        236
   ```

   The answer is still right, but the queue received 7,081 pushes for 3,600 cells, and it grew twice as large. In an open grid, most cells are reached from two neighbours at the same distance, and both copies go into the queue. On graphs with many edges per vertex the duplicates multiply further. Mark a cell when you first discover it, and every cell enters the queue exactly once.

2. **Write DFS with recursion.** The recursive version is shorter and reads nicely, but each step deeper is one Python call frame.

   ```bash
   python3 maze.py --kind perfect --rows 40 --cols 40 --recursive --no-draw
   ```

   Expected output (real run):

   ```text
   maze: kind=perfect size=81x81 open cells=3199 seed=21

   DFS recursive: RecursionError (Python's recursion limit is 1,000 frames)

   search            path length  cells visited  peak frontier     pushes
   ---------------- ------------ -------------- -------------- ----------
   BFS                      1376          2,526              8      2,531
   DFS                      1376          1,563             43      1,605
   ```

   The only path from S to G is 1,376 steps long, so a recursive DFS must be at least that deep, which is more than Python allows by default. The iterative DFS keeps its stack in a list and has no limit. Raising the limit with `sys.setrecursionlimit` only moves the crash: deep enough recursion overflows the C stack and kills the process.

3. **Compare on a smaller grid.** Run the same flags on a 20 × 20 open grid and check that recursion is fine there:

   ```bash
   python3 maze.py --kind open --rows 20 --cols 20 --recursive --no-draw
   ```

   ```text
   search            path length  cells visited  peak frontier     pushes
   ---------------- ------------ -------------- -------------- ----------
   BFS                        38            400             20        400
   DFS recursive              38             39              -          -
   DFS                        38             39             38         76
   ```

   Small tests pass and large inputs crash. This is why you should test graph code on large inputs, and not only on small ones.

## Questions

1. In step 1, why did BFS visit 265 cells to find a path of 96 steps?
2. The BFS frontier peaked at 3 cells in the perfect maze and 60 cells in the 60 × 60 open grid. What property of the graph sets the frontier size?
3. Why must BFS mark a cell when it is pushed to get the "each cell enters the queue once" bound, while DFS in this file marks when popped?
4. How would you change `bfs` to return the distance from S to **every** cell? What is the cost?
5. Each step in a maze costs 1. What goes wrong with BFS if some cells cost 5 to enter (mud)?

## Solution notes

1. BFS explores every cell closer than G before it reaches G. G sits in the far corner of a maze with loops, so almost every other cell is closer. BFS's visit count depends on where the goal is, not on the path length.
2. The number of cells at the same distance from S. In a corridor maze that is a handful; in an open n × n grid the "ring" at distance d has up to about 2d cells, so the frontier grows with the side length.
3. With BFS, a cell pushed twice would be expanded twice at the same distance, wasting work. Marking on push is safe because the first discovery is always via a shortest path. DFS must mark on pop to get true depth-first order. If it marked on push, a cell reached early through a sibling would be "claimed" too early and the order would no longer follow the deepest branch. Its pushes are still bounded by the number of edges.
4. Do not stop at G: keep going until the queue is empty and return the `prev` (or a `dist`) dictionary. The cost is O(V + E), which is the same bound as one search in the worst case.
5. BFS counts steps, not cost. It would happily walk through mud because the path has fewer steps. You need Dijkstra's algorithm (lab 9), which pulls the cheapest known cell from a priority queue instead of the oldest.

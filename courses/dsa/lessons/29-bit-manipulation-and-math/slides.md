---
title: "Bit manipulation and maths"
subtitle: "Module 6: Dynamic programming and beyond"
---

<!-- layout: title -->
# Bit manipulation and maths
Masks, two's complement, modular arithmetic, primes and gcd.

???
This lesson collects the bit and number tricks that sit next to dynamic programming in real problems. Bitmasks are often DP states, and DP answers are often reported modulo a prime. We will also cover what is different about Python's integers.

---

<!-- layout: numbers -->
# Small tricks, big savings
- **1 int** instead of a 20-item list for 20 flags
- **About 300,000 digits** in C(1,000,000, 500,000)
- **About 60 rounds** for an exponent of 10¹⁸
- **78,498** primes below one million, by sieve in well under a second

???
Packing flags into an integer saves memory and makes set operations single instructions. Exact combinatorics overflows into huge numbers, so problems ask for answers modulo a prime. Fast exponentiation and the sieve keep the work logarithmic or near-linear.

---

<!-- layout: diagram -->
# Why x & (x - 1) clears the lowest 1
```mermaid
flowchart LR
    X["x = 00101100"] --> A["AND"]
    M["x - 1 = 00101011"] --> A
    A --> R["00101000"]
```
Subtracting 1 flips the lowest 1 and every 0 below it.

???
Subtracting one turns the lowest set bit into zero and all the zeros beneath it into ones. The higher bits do not change. AND with the original keeps the higher bits and clears everything from the lowest one down.

---

<!-- layout: anim -->
# Counting bits by clearing them

```anim
{
  "type": "array",
  "title": "Popcount with x & (x - 1)",
  "frames": [
    {"values": ["0", "0", "1", "0", "1", "1", "0", "0"], "caption": "x = 44 is 00101100 in 8 bits. Count its 1 bits by clearing them."},
    {"values": ["0", "0", "1", "0", "1", "0", "1", "1"], "pointers": {"low": 5}, "highlight": [7, 6, 5], "caption": "x - 1 = 43: the lowest 1 becomes 0 and the zeros below become 1."},
    {"values": ["0", "0", "1", "0", "1", "0", "0", "0"], "pointers": {"low": 5}, "highlight": [5], "caption": "x & (x - 1) = 40. One set bit gone; count = 1."},
    {"values": ["0", "0", "1", "0", "0", "1", "1", "1"], "pointers": {"low": 4}, "highlight": [7, 6, 5, 4], "caption": "x - 1 = 39: the lowest 1 becomes 0 and the zeros below become 1."},
    {"values": ["0", "0", "1", "0", "0", "0", "0", "0"], "pointers": {"low": 4}, "highlight": [4], "caption": "x & (x - 1) = 32. One set bit gone; count = 2."},
    {"values": ["0", "0", "0", "1", "1", "1", "1", "1"], "pointers": {"low": 2}, "highlight": [7, 6, 5, 4, 3, 2], "caption": "x - 1 = 31: the lowest 1 becomes 0 and the zeros below become 1."},
    {"values": ["0", "0", "0", "0", "0", "0", "0", "0"], "pointers": {"low": 2}, "highlight": [2], "caption": "x & (x - 1) = 0. One set bit gone; count = 3."},
    {"values": ["0", "0", "0", "0", "0", "0", "0", "0"], "muted": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "x is 0 after 3 rounds, so 44 has 3 set bits."}
  ]
}
```

The loop runs once per 1 bit, not once per position.

???
Forty-four is zero zero one zero one one zero zero. Each round, x minus one flips the lowest one and the zeros below it, and the AND clears that bit. After three rounds x is zero, so forty-four has three set bits.

---

<!-- layout: bullets -->
# Python ints are unbounded
- Bitwise ops act like **infinite two's complement**
- `~x == -x - 1`, so `~5 == -6`
- `bin(-5)` is `'-0b101'`: sign plus magnitude
- `-5 & 0xFF == 251` shows the low 8 bits
- Mask with `0xFFFFFFFF` to emulate 32 bits

???
Python never overflows. Negative numbers behave as if they had infinitely many leading ones, so loops that shift until zero never end on negative input. When a problem assumes thirty-two-bit integers, mask at every step.

---

<!-- layout: code -->
# Bit identities to know cold
```python
x = 44
assert x & (x - 1) == 40        # clear lowest set bit
assert x & -x == 4              # isolate lowest set bit
assert (64 & 63) == 0           # power of two test
assert x.bit_count() == 3       # popcount, Python 3.10+
assert (x >> 3) & 1 == 1        # is bit 3 set?
assert x | (1 << 0) == 45       # set bit 0
assert x & ~(1 << 2) == 40      # clear bit 2
```

???
These seven lines cover most interview bit questions. Each one is a single operation. Say out loud why it works on the bit pattern, not just that it does.

---

<!-- layout: anim -->
# Every subset is a number

```anim
{
  "type": "array",
  "title": "Every subset of {a, b, c} as a 3-bit mask",
  "frames": [
    {"values": ["0", "0", "0"], "highlight": [], "caption": "mask 0 = 000 -> the empty set. Bit 0 is a, bit 1 is b, bit 2 is c."},
    {"values": ["0", "0", "1"], "highlight": [2], "caption": "mask 1 = 001 -> {a}."},
    {"values": ["0", "1", "0"], "highlight": [1], "caption": "mask 2 = 010 -> {b}."},
    {"values": ["0", "1", "1"], "highlight": [2, 1], "caption": "mask 3 = 011 -> {a, b}."},
    {"values": ["1", "0", "0"], "highlight": [0], "caption": "mask 4 = 100 -> {c}."},
    {"values": ["1", "0", "1"], "highlight": [2, 0], "caption": "mask 5 = 101 -> {a, c}."},
    {"values": ["1", "1", "0"], "highlight": [1, 0], "caption": "mask 6 = 110 -> {b, c}."},
    {"values": ["1", "1", "1"], "highlight": [2, 1, 0], "caption": "mask 7 = 111 -> {a, b, c}."}
  ]
}
```

Counting 0 to 2ⁿ − 1 lists every subset once.

???
Bit zero stands for a, bit one for b, bit two for c. Counting from zero to seven walks through all eight subsets, from the empty set to the full set. That is why bitmasks work as DP states when n is up to about twenty.

---

<!-- layout: section -->
# Modular arithmetic
Keep numbers small by reducing after every step.

???
When results are huge, problems ask for them modulo a prime such as ten to the nine plus seven. Addition, subtraction and multiplication survive reduction. Division needs a modular inverse.

---

<!-- layout: bullets -->
# Rules on the clock
- Reduce after every `+`, `-` and `*`
- Python's `%` returns a value in `[0, m)` for positive m
- Divide by multiplying with an **inverse**
- Prime p: inverse of b is `pow(b, p - 2, p)`
- Python 3.8+: `pow(b, -1, m)` when `gcd(b, m) == 1`

???
Think of a clock that wraps at m. Python's modulo already gives a non-negative result, so minus seven mod three is two. For division, Fermat's little theorem gives the inverse modulo a prime, and modern Python computes it directly with a negative exponent.

---

<!-- layout: anim -->
# Square-and-multiply

```anim
{
  "type": "array",
  "title": "Square-and-multiply for pow(3, 13, 7)",
  "frames": [
    {"values": ["1", "1", "0", "1"], "caption": "Compute 3^13 mod 7. 13 is 1101 in binary. Start result = 1, base = 3."},
    {"values": ["1", "1", "0", "1"], "pointers": {"bit": 3}, "highlight": [3], "done": [], "caption": "Bit is 1: result = 1 x 3 mod 7 = 3. Base squares to 2."},
    {"values": ["1", "1", "0", "1"], "pointers": {"bit": 2}, "highlight": [2], "done": [3], "caption": "Bit is 0: result stays 3. Base squares to 4."},
    {"values": ["1", "1", "0", "1"], "pointers": {"bit": 1}, "highlight": [1], "done": [2, 3], "caption": "Bit is 1: result = 3 x 4 mod 7 = 5. Base squares to 2."},
    {"values": ["1", "1", "0", "1"], "pointers": {"bit": 0}, "highlight": [0], "done": [1, 2, 3], "caption": "Bit is 1: result = 5 x 2 mod 7 = 3. Base squares to 4."},
    {"values": ["1", "1", "0", "1"], "done": [0, 1, 2, 3], "caption": "Answer 3, same as pow(3, 13, 7). Four rounds, one per bit, instead of 12 multiplications."}
  ]
}
```

13 = 8 + 4 + 1, so the result picks up 3⁸, 3⁴ and 3¹.

???
Walk the exponent's bits from the lowest. The base squares every round. When the bit is one, we multiply it into the result. Four rounds give three to the thirteen mod seven equals three, the same as pow.

---

<!-- layout: section -->
# Primes and gcd
Two algorithms over two thousand years old that still run everywhere.

???
The sieve of Eratosthenes and Euclid's algorithm are both ancient, and both are still the right tools today. One finds every prime up to a bound, the other finds the largest common divisor of two numbers.

---

<!-- layout: anim -->
# The sieve up to 17

```anim
{
  "type": "array",
  "title": "Sieve of Eratosthenes up to 17",
  "frames": [
    {"values": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], "caption": "Numbers 2 to 17. Assume all are prime until crossed out."},
    {"values": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], "pointers": {"p": 0}, "highlight": [2, 4, 6, 8, 10, 12, 14], "muted": [2, 4, 6, 8, 10, 12, 14], "caption": "p = 2 is prime. Cross out from 4 upward in steps of 2."},
    {"values": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], "pointers": {"p": 1}, "highlight": [7, 13], "muted": [2, 4, 6, 7, 8, 10, 12, 13, 14], "caption": "p = 3 is prime. Cross out from 9 upward in steps of 3."},
    {"values": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], "pointers": {"p": 2}, "muted": [2, 4, 6, 7, 8, 10, 12, 13, 14], "caption": "4 is already crossed out, so its multiples are too. Skip it."},
    {"values": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], "done": [0, 1, 3, 5, 9, 11, 15], "muted": [2, 4, 6, 7, 8, 10, 12, 13, 14], "caption": "5 squared is 25, past 17. Stop. Survivors are prime: 2, 3, 5, 7, 11, 13, 17."}
  ]
}
```

Start crossing at p², stop when p² exceeds n.

???
Two crosses out four, six, eight and so on. Three starts at nine, because six was already crossed by two. Four is already crossed, so we skip it. Five squared is twenty-five, past seventeen, so we stop, and the survivors are prime.

---

<!-- layout: code -->
# Euclid's gcd
```python
def gcd(a: int, b: int) -> int:
    while b:
        a, b = b, a % b
    return abs(a)

assert gcd(252, 198) == 18
# 252,198 -> 198,54 -> 54,36 -> 36,18 -> 18,0
```

???
Any common divisor of a and b also divides a mod b, so the gcd does not change when we replace the pair. The numbers shrink fast, giving O of log of the smaller number steps. In real code, use math dot gcd.

---

<!-- layout: compare -->
# Bitmask versus Python set
## Bitmask
- O(1) membership and union
- Tiny memory
- Only for small numbered universes
## Python set
- Any hashable items, any size
- Readable
- More memory per element

???
Use a bitmask when the universe is small and numbered, especially as a DP state. Use a set when items are arbitrary or the universe is large. Readability matters too, so reach for masks when the speed or the state space needs them.

---

<!-- layout: quiz -->
# What does `~7` evaluate to in Python?
- 248
- 4294967288
- -8 (correct)
- 0

???
Python ints act like infinite two's complement, so not x equals minus x minus one. Not seven is minus eight. The other values assume a fixed width of eight or thirty-two bits, which Python does not have.

---

<!-- layout: recap -->
# Recap
- `x & (x - 1)` clears the lowest 1; `x & -x` isolates it
- Python ints are unbounded: mask to emulate fixed width
- Masks 0 to 2ⁿ − 1 enumerate every subset
- Reduce mod m at each step; `pow(a, b, m)` is O(log b)
- Sieve from p²; Euclid's gcd is O(log min(a, b))

???
These tools appear inside larger solutions all the time. Next lesson pulls the whole course together into an interview strategy, with a full mock interview and a pattern cheat sheet.

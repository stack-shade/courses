---
title: "Bit manipulation and maths"
slug: "29-bit-manipulation-and-math"
number: 29
module: "dynamic-programming"
summary: "Two's complement and Python's unbounded ints, x & (x - 1), bitmask subsets, modular arithmetic with pow(a, b, m), the sieve of Eratosthenes and Euclid's gcd."
objectives:
  - "Use bitwise operations and masks, including two's complement in Python"
  - "Apply modular arithmetic and fast exponentiation"
  - "Compute primes with a sieve and gcd with Euclid's algorithm"
prerequisites: ["02-big-o-and-complexity", "26-dynamic-programming-fundamentals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), chapter 31: Number-Theoretic Algorithms"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "Python docs: built-in pow()"
    url: "https://docs.python.org/3/builtins/functions.html#pow"
  - title: "Python docs: bitwise operations on integer types"
    url: "https://docs.python.org/3/builtins/stdtypes.html#bitwise-operations-on-integer-types"
  - title: "Python docs: math.gcd and math.lcm"
    url: "https://docs.python.org/3/library/math.html#math.gcd"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A feature-flag service stores, for each user, which of 20 experiments they are enrolled in. As a list of 20 booleans in Python, that is a list object plus 20 pointers, well over 200 bytes per user. As one integer whose bits are the flags, it is a single small int, and checking "is flag 7 on?" is one AND instruction.

A puzzle asks for the number of ways to choose 500,000 items from 1,000,000. The exact answer has about 300,000 decimal digits. Contest and interview problems ask for it "modulo 1,000,000,007" instead, and computing it that way needs modular arithmetic and a fast power function.

A test generator needs every prime below 10 million. Checking each number by trial division up to its square root costs about 10⁷ × 3,000 operations in the worst case. The sieve of Eratosthenes does it in roughly 10⁷ × log log 10⁷ ≈ 3 × 10⁷ simple steps.

None of this is dynamic programming, but it shows up beside DP constantly: bitmasks are DP states, and DP answers are often reported modulo a prime. This lesson collects the bit and number tricks that interviewers expect you to know cold, with the Python details that differ from C or Java.

## Mental model

An integer is a row of switches. Bit `i` is worth 2ⁱ. Bitwise operators act on every switch at once, in parallel, in one machine instruction for fixed-size ints.

```mermaid
flowchart LR
    X["x = 44 = 00101100"] --> M["x - 1 = 00101011"]
    X --> A["x AND x-1"]
    M --> A
    A --> R["00101000: lowest 1 cleared"]
```

Notice what subtracting 1 does: it turns the lowest 1 bit into 0 and every 0 below it into 1, leaving the higher bits alone. AND-ing with the original then clears exactly that lowest 1. Most bit tricks are a short argument like this about what one arithmetic step does to the bit pattern.

For numbers, the mental model is a clock. Arithmetic modulo m wraps around at m, just as hours wrap at 12. Addition, subtraction and multiplication all work on the clock, so you can reduce after every step and keep the numbers small.

## Bits in Python: operators and two's complement

| Operator | Meaning | Example | Result |
|---|---|---|---|
| `a & b` | AND: 1 where both are 1 | `0b1100 & 0b1010` | `0b1000` (8) |
| `a \| b` | OR: 1 where either is 1 | `0b1100 \| 0b1010` | `0b1110` (14) |
| `a ^ b` | XOR: 1 where they differ | `0b1100 ^ 0b1010` | `0b0110` (6) |
| `~a` | NOT: flip every bit | `~5` | `-6` |
| `a << k` | shift left: multiply by 2ᵏ | `3 << 4` | `48` |
| `a >> k` | shift right: floor-divide by 2ᵏ | `-5 >> 1` | `-3` |

### Two's complement

Hardware stores a signed n-bit integer in **two's complement**: the top bit is worth −2ⁿ⁻¹ instead of +2ⁿ⁻¹. In 8 bits, `11111011` is −128 + 123 = −5. The rule to negate is "flip every bit, then add 1", so `-x == ~x + 1`. Addition works the same way for signed and unsigned values, which is why hardware uses it.

```mermaid
flowchart LR
    P["5 = 00000101"] --> F["flip every bit: 11111010"]
    F --> A["add 1: 11111011"]
    A --> V["read: -128 + 123 = -5"]
    V --> C["check: 11111011 + 00000101 = 1 00000000"]
```

Notice the last box. Adding 5 and −5 in 8 bits gives a 9-bit result whose low 8 bits are all zero; the carry falls off the end. That is the whole reason two's complement exists: the adder circuit does not need to know whether the numbers are signed. It also explains the asymmetric range. Eight bits hold −128 to 127, so negating −128 overflows back to −128 in a fixed-width language. In Python it simply becomes 128, because nothing falls off the end.

Python ints are **unbounded**: they grow to whatever size the value needs, with no 32-bit or 64-bit overflow. The Python docs say bitwise operations behave as if negative numbers were written in two's complement with an infinite number of leading 1 bits. That gives three surprises:

- `bin(-5)` prints `'-0b101'`, a sign and a magnitude, not a bit pattern.
- `~x` is always `-x - 1`, so `~5 == -6`, not 250 or 4,294,967,290.
- To see or emulate a fixed width, mask: `-5 & 0xFF == 251`, which is `11111011`.

```python
assert bin(-5) == "-0b101"
assert ~5 == -6 and ~-1 == 0
assert -5 & 0xFF == 0b11111011 == 251
assert -5 >> 1 == -3            # arithmetic shift: floor division

def to_int32(x: int) -> int:
    """Wrap any Python int to a signed 32-bit value, as C or Java would."""
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x >= 1 << 31 else x

assert to_int32(2**31) == -2**31          # overflow wraps around
assert to_int32(-1) == -1
assert to_int32(0xFFFFFFFF + 6) == 5
```

Each of these is O(1) for word-sized values; on huge Python ints, bitwise operations cost O(number of bits). If an interview problem says "assume 32-bit integers" (reversing bits, adding without `+`), mask with `0xFFFFFFFF` at every step, or your Python loop may never terminate on negative inputs, because the infinite leading 1s never shift out.

## The x & (x - 1) family

From the mental model: `x & (x - 1)` clears the lowest set bit. Three uses follow directly.

1. **Power of two test.** A power of two has exactly one 1 bit, so clearing it leaves 0: `x > 0 and x & (x - 1) == 0`.
2. **Count set bits** (popcount). Clear the lowest bit until nothing is left; the loop runs once per 1 bit, not once per bit position. This is often called Kernighan's method.
3. **Lowest set bit itself.** `x & -x` keeps only the lowest 1, because `-x = ~x + 1` flips everything above it.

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

Notice that the loop ran 3 times for 44, one round per 1 bit, even though 44 needs 6 bit positions. For a sparse 64-bit mask, that is a big saving.

```python
def popcount(x: int) -> int:
    count = 0
    while x:
        x &= x - 1        # clear the lowest set bit
        count += 1
    return count

def is_power_of_two(x: int) -> bool:
    return x > 0 and x & (x - 1) == 0

assert popcount(44) == 3 == (44).bit_count()   # int.bit_count: Python 3.10+
assert [is_power_of_two(v) for v in (0, 1, 2, 6, 64)] == [False, True, True, False, True]
assert 44 & -44 == 4                            # lowest set bit: 00000100

# XOR cancels pairs: the one value that appears once survives
logs = [7, 3, 9, 3, 7]
lone = 0
for v in logs:
    lone ^= v
assert lone == 9
```

`popcount` runs in O(k) for k set bits and O(1) space. In real code use `int.bit_count()` (Python 3.10 and later), which is implemented in C. The XOR trick at the end is O(n) time and O(1) space, against O(n) space for a counting dictionary.

Why the XOR trick works: `v ^ v == 0`, `v ^ 0 == v`, and XOR is commutative and associative, so the order of the log does not matter. Every value that appears twice cancels itself out, and only the lone value is left. The same three facts let you swap two variables without a temporary, though in Python `a, b = b, a` is clearer.

## Bitmasks as sets

With n ≤ about 20 items, a subset fits in an int: bit `i` is 1 if item `i` is in the set. The integers 0 to 2ⁿ − 1 are then *every* subset, in a fixed order, with no recursion.

| Set operation | Bitmask expression |
|---|---|
| Is item i in S? | `S >> i & 1` |
| Add item i | `S \| (1 << i)` |
| Remove item i | `S & ~(1 << i)` |
| Union, intersection | `S \| T`, `S & T` |
| Size of S | `S.bit_count()` |
| All n items | `(1 << n) - 1` |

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

Notice that counting 0 to 7 in binary walks through all 8 subsets of {a, b, c}, each exactly once.

```python
def subsets(items: list[str]) -> list[list[str]]:
    n = len(items)
    return [[items[i] for i in range(n) if mask >> i & 1] for mask in range(1 << n)]

assert subsets(["a", "b", "c"])[5] == ["a", "c"]     # 5 = 101
assert len(subsets(list("abcdefghij"))) == 1024

def submasks(mask: int) -> list[int]:
    """Every subset of the set bits of mask, largest first, then 0."""
    out, sub = [], mask
    while sub:
        out.append(sub)
        sub = (sub - 1) & mask
    return out + [0]

assert submasks(0b101) == [0b101, 0b100, 0b001, 0]
```

Listing all subsets is O(2ⁿ·n) time. The `submasks` loop visits only subsets of one mask; summed over every mask of n bits it is O(3ⁿ) in total, a standard fact used in bitmask DP.

Bitmasks are also DP states. "Visit all n sites once, cheapest order" has state `(visited_mask, current_site)`: 2ⁿ·n states with O(n) work each, so O(2ⁿ·n²). For n = 15 that is about 7.4 million steps, compared with 15! ≈ 1.3 × 10¹² orderings.

## Modular arithmetic and fast powers

Results that would be astronomically large are reported modulo a prime, usually `MOD = 10**9 + 7`. Three rules let you reduce after every step:

- `(a + b) % m == ((a % m) + (b % m)) % m`
- `(a - b) % m == ((a % m) - (b % m)) % m`, and Python's `%` already returns a value in `[0, m)` for positive m: `-7 % 3 == 2`.
- `(a * b) % m == ((a % m) * (b % m)) % m`

Division is the exception. To divide by `b` modulo a prime `p`, multiply by the **modular inverse** of `b`: the number `y` with `b·y ≡ 1 (mod p)`. Fermat's little theorem gives `y = b^(p-2) mod p`, and since Python 3.8 `pow(b, -1, m)` computes the inverse directly (it raises `ValueError` if none exists, that is if `gcd(b, m) != 1`).

### Fast exponentiation

`pow(a, b, m)` with three arguments computes aᵇ mod m in O(log b) multiplications, using **square-and-multiply**. Write b in binary. Walk its bits from lowest to highest; keep a `base` that squares at every step (a, a², a⁴, a⁸, ...), and multiply it into the result whenever the current bit is 1.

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

Notice that 13 = 8 + 4 + 1, so the result picks up 3⁸, 3⁴ and 3¹ and skips 3². Each step needs only one or two multiplications of numbers smaller than 7.

```python
def power_mod(a: int, b: int, m: int) -> int:
    result, base = 1, a % m
    while b:
        if b & 1:                      # this bit of the exponent is set
            result = result * base % m
        base = base * base % m         # a, a^2, a^4, a^8, ...
        b >>= 1
    return result % m

assert power_mod(3, 13, 7) == pow(3, 13, 7) == 3
assert power_mod(2, 10**18, 10**9 + 7) == pow(2, 10**18, 10**9 + 7)
assert power_mod(5, 0, 1) == pow(5, 0, 1) == 0
assert pow(3, -1, 7) == 5 and 3 * 5 % 7 == 1      # modular inverse, Python 3.8+
```

O(log b) time: an exponent of 10¹⁸ takes about 60 rounds instead of 10¹⁸ multiplications. O(1) space. Use the built-in `pow` in real code; write `power_mod` when asked to show how it works.

## Primes and gcd

### The sieve of Eratosthenes

To find every prime up to n, start with every number marked "maybe prime". Take the smallest unmarked number p; it is prime. Cross out its multiples. Repeat. Two refinements make it fast:

- Start crossing at p², because smaller multiples k·p with k < p were already crossed out by k's prime factors.
- Stop when p² > n. Any composite number up to n has a prime factor no larger than √n.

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

Notice how little work happened: crossing for 2 and 3 only, then 4 was skipped and the loop stopped at 5, because 25 > 17. Every survivor is prime.

```python
def primes_up_to(n: int) -> list[int]:
    if n < 2:
        return []
    is_prime = bytearray([1]) * (n + 1)      # one byte per number
    is_prime[0] = is_prime[1] = 0
    p = 2
    while p * p <= n:
        if is_prime[p]:
            is_prime[p * p :: p] = bytes(len(range(p * p, n + 1, p)))  # cross out
        p += 1
    return [i for i in range(n + 1) if is_prime[i]]

assert primes_up_to(17) == [2, 3, 5, 7, 11, 13, 17]
assert primes_up_to(1) == []
assert len(primes_up_to(1_000_000)) == 78_498
```

Time O(n log log n), which in practice is close to linear. Space O(n): about 10 MB of bytes for n = 10⁷. Use it when you need many primes or many primality checks up to a known bound. For a single large number, trial division up to √n (or a probabilistic test) is better.

### Greatest common divisor: Euclid's algorithm

The gcd of a and b is the largest number dividing both. Euclid's observation: any common divisor of a and b also divides `a % b`, so `gcd(a, b) == gcd(b, a % b)`, and `gcd(a, 0) == a`.

```mermaid
flowchart LR
    S["gcd(252, 198)"] --> T1["gcd(198, 54)"]
    T1 --> T2["gcd(54, 36)"]
    T2 --> T3["gcd(36, 18)"]
    T3 --> T4["gcd(18, 0) = 18"]
```

Notice how fast the numbers shrink. CLRS shows the number of steps is O(log min(a, b)); the worst case is two consecutive Fibonacci numbers.

```python
import math

def gcd(a: int, b: int) -> int:
    while b:
        a, b = b, a % b
    return abs(a)

def lcm(a: int, b: int) -> int:
    return abs(a // gcd(a, b) * b) if a and b else 0   # divide first: smaller numbers

assert gcd(252, 198) == 18 == math.gcd(252, 198)
assert gcd(17, 5) == 1 and gcd(0, 9) == 9
assert lcm(4, 6) == 12 == math.lcm(4, 6)               # math.lcm: Python 3.9+
assert gcd(832040, 514229) == 1                        # consecutive Fibonacci numbers
```

O(log min(a, b)) time, O(1) space. In real code, use `math.gcd` and `math.lcm`.

## Worked example

A lottery tool must report C(n, k), the number of ways to choose k of n numbers, modulo 1,000,000,007, for up to 100,000 queries with n ≤ 1,000,000.

**Step 1: the formula.** C(n, k) = n! / (k! · (n − k)!). The division is the problem: you cannot reduce the factorials modulo p and then divide normally.

**Step 2: check the modulus.** p = 1,000,000,007 is prime, and every factorial up to 10⁶! is a product of numbers smaller than p, so none is divisible by p. Every such factorial therefore has a modular inverse.

**Step 3: precompute.** Build `fact[i] = i! mod p` for i up to N in one pass. Compute `inv_fact[N] = pow(fact[N], p - 2, p)` once, by Fermat. Then walk down: `inv_fact[i-1] = inv_fact[i] · i mod p`, because 1/(i−1)! = i / i!.

**Step 4: answer each query in O(1).** `C(n, k) = fact[n] · inv_fact[k] · inv_fact[n-k] mod p`.

```python
from math import comb

MOD = 10**9 + 7

def build(N: int) -> tuple[list[int], list[int]]:
    fact = [1] * (N + 1)
    for i in range(1, N + 1):
        fact[i] = fact[i - 1] * i % MOD
    inv_fact = [1] * (N + 1)
    inv_fact[N] = pow(fact[N], MOD - 2, MOD)        # Fermat: one fast power
    for i in range(N, 0, -1):
        inv_fact[i - 1] = inv_fact[i] * i % MOD
    return fact, inv_fact

fact, inv_fact = build(1000)

def choose(n: int, k: int) -> int:
    if k < 0 or k > n:
        return 0
    return fact[n] * inv_fact[k] % MOD * inv_fact[n - k] % MOD

assert choose(5, 2) == 10
assert choose(1000, 500) == comb(1000, 500) % MOD   # matches exact arithmetic
assert choose(10, 11) == 0
assert all(fact[i] * inv_fact[i] % MOD == 1 for i in range(1001))
print(choose(1000, 500))
```

**Step 5: complexity.** Precomputation is O(N + log p): two linear passes plus one fast power of about 30 rounds. Each query is O(1). For N = 10⁶ that is about 2 million multiplications up front, then 100,000 queries at 3 multiplications each. Space O(N) for two arrays. Computing each C(n, k) exactly with big integers would cost far more per query and produce numbers with hundreds of thousands of digits.

**Step 6: the check.** The asserts compare against `math.comb`, which computes the exact value. Testing a fast modular method against slow exact arithmetic on small inputs is the same habit as testing DP against brute force.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Bitmask set | Compact; O(1) membership; fast union and intersection | Limited to small universes; less readable | n ≤ about 20 to 25 for enumeration, or flags packed into words |
| Python `set` | Readable; any size; any hashable item | More memory; slower per operation | The universe is large or not numbered 0 to n − 1 |
| `pow(a, b, m)` | O(log b); built in | Needs a modulus to stay small | Large exponents, inverses modulo a prime |
| Sieve | All primes to n in near-linear time | O(n) memory | Many primes or many checks up to a known bound |
| Trial division | O(√n) per number, no memory | Slow for many queries | One or a few numbers to test |

Failure modes:

- **Infinite loops on negative numbers.** `while x: x >>= 1` never ends for negative x in Python, because the sign bits are unbounded. Mask to a fixed width first.
- **Overflow habits from other languages.** Python will not overflow, so code that relies on wrap-around (hashes, 32-bit puzzles) silently gives different answers. Wrap explicitly with a mask.
- **Dividing under a modulus.** `(a // b) % m` is not `(a % m) // (b % m)`. Multiply by the modular inverse instead, and only when the modulus is prime or `gcd(b, m) == 1`.

## Common mistakes

- **Precedence of `&` and `==`:** in Python, comparisons bind *more loosely* than `&`, so `x & 1 == 0` works, but in C and Java it does not. Parenthesise anyway: `(x & 1) == 0`.
- **Reading `bin(-5)` as a bit pattern:** it is sign plus magnitude. Use `format(x & 0xFF, "08b")` to see the low 8 bits.
- **Starting the sieve at 2·p instead of p²:** still correct, but slower. Start at p² and stop when p² > n.
- **Forgetting to reduce inside loops:** `result = result * base` without `% m` makes Python ints grow to millions of digits and the loop crawls. Reduce after every multiplication.
- **Using `pow(a, -1, m)` with a non-coprime modulus:** it raises `ValueError`. Check `math.gcd(a, m) == 1` first.
- **Computing lcm as `a * b // gcd(a, b)` in fixed-width languages:** the product can overflow. Divide first: `a // gcd(a, b) * b`.

## In an interview

Bit questions are short and test whether you know the identities: count set bits, check a power of two, find the element that appears once, reverse bits, generate all subsets. Maths questions test modular arithmetic ("return it modulo 10⁹ + 7"), primes (count primes below n) and gcd (simplify a fraction, find a repeating period).

A strong answer states the identity, explains in one sentence why it works on the bit pattern, and mentions the Python-specific detail: unbounded ints, `bit_count`, three-argument `pow`.

Likely follow-ups:

- **"Why does `x & (x - 1)` clear the lowest set bit?"** Subtracting 1 flips the lowest 1 to 0 and the zeros below it to 1; AND with the original keeps the higher bits and zeroes the rest.
- **"How would this behave for negative numbers in Python?"** As infinite two's complement. Loops that shift until zero never end, so mask to 32 or 64 bits.
- **"How do you compute a modular inverse?"** If the modulus p is prime, `pow(b, p - 2, p)` by Fermat; in Python 3.8 and later, `pow(b, -1, m)` whenever `gcd(b, m) == 1`.

## Practice

1. A permissions system stores flags in an int. User mask `0b10110` has which flags (bit positions) set, and what is the mask after removing flag 2 and adding flag 0?

> [!TIP]
> **Answer:** Bits 1, 2 and 4 are set (2 + 4 + 16 = 22). Removing flag 2: `22 & ~(1 << 2) = 18` (`0b10010`). Adding flag 0: `18 | 1 = 19` (`0b10011`). Each operation is O(1).

2. A sensor reports values from 1 to 50,000. Using a sieve, how many of those values are prime, and what are the time and space costs?

> [!TIP]
> **Answer:** 5,133 primes up to 50,000. `len(primes_up_to(50_000))` gives it. Time O(n log log n), space O(n) bytes: about 50 KB.

3. A game doubles a score each round, starting from 1, and reports it modulo 1,000,000,007. What is the score after 10¹² rounds, and how many multiplications does `pow` need?

> [!TIP]
> **Answer:** `pow(2, 10**12, 10**9 + 7)`. 10¹² has 40 bits, so square-and-multiply needs about 40 squarings plus at most 40 multiplications: O(log b). A plain loop would need 10¹² steps.

## Recap

- Bit i is worth 2ⁱ; `&`, `|`, `^`, `~`, `<<`, `>>` act on all bits at once.
- Python ints are unbounded and act like infinite two's complement: `~x == -x - 1`, `bin(-5) == '-0b101'`; mask with `0xFFFFFFFF` to emulate 32 bits.
- `x & (x - 1)` clears the lowest set bit: power-of-two test, popcount in O(set bits); `x & -x` isolates it.
- A mask from 0 to 2ⁿ − 1 enumerates every subset; bitmask DP handles n up to about 20.
- Reduce mod m after every add and multiply; divide with a modular inverse; `pow(a, b, m)` is O(log b).
- Sieve from p² while p² ≤ n: O(n log log n). Euclid's gcd is O(log min(a, b)).

## Further reading

- [Introduction to Algorithms (CLRS), chapter 31](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): Euclid's algorithm and its running time, modular arithmetic, and repeated squaring.
- [Python docs: pow()](https://docs.python.org/3/builtins/functions.html#pow): three-argument `pow`, and negative exponents for modular inverses since Python 3.8.
- [Python docs: bitwise operations on integer types](https://docs.python.org/3/builtins/stdtypes.html#bitwise-operations-on-integer-types): how Python defines bitwise operators on unbounded integers, plus `int.bit_count` and `int.bit_length`.
- [Python docs: math.gcd](https://docs.python.org/3/library/math.html#math.gcd): `gcd` and `lcm` with any number of arguments.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): the course's treatment of integer arithmetic and the word-RAM model behind "O(1) bit operations".

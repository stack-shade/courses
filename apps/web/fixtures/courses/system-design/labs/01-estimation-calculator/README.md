---
title: "Build an estimation calculator"
slug: "01-estimation-calculator"
number: 1
afterLesson: "03-back-of-the-envelope-estimation"
summary: "Turn DAU into QPS, storage and bandwidth."
estimatedMinutes: 30
status: "review"
---

## Goal

Build a calculator that prints QPS and storage.

## Setup

Python 3.10+.

## Steps

1. Run the calculator.

   ```bash
   python3 estimate.py --dau 1000000
   ```

## Break it

Set requests per user to 0.

## Questions

What is peak QPS?

## Solution notes

Multiply the average by the peak factor.

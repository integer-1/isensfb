# isensfb

> This project is at an early stage. This README is an initial draft and will grow along with the code.

## Overview

_TODO: Describe what isensfb does and who it is for._

## Data

`data/beoltoon_daily_sales_final.csv` holds daily sales and cost records per store. The file is UTF-8 encoded, and store names are in Korean and labeled as fictional ("가상").

- **Period:** 2026-11-23 to 2026-12-21 (29 days)
- **Stores:** 30 (`BT001`–`BT030`), 5 in each of 6 areas
- **Rows:** 870 (one per store per day)

| Column | Description |
| --- | --- |
| `date` | Business date (`YYYY-MM-DD`) |
| `store_id` | Store identifier |
| `store_name` | Store name |
| `area_id` | Area: `SEOUL`, `INCHEON`, `GYEONGGI`, `CHUNGCHEONG`, `JEOLLA`, `GYEONGSANG` |
| `customer_count` | Number of customers |
| `usage_sales` | Sales from usage fees |
| `food_sales` | Sales from food |
| `total_sales` | `usage_sales` + `food_sales` |
| `total_work_hours` | Total staff work hours |
| `labor_cost` | Labor cost (`total_work_hours` × 12,000) |
| `food_cost` | Cost of food |
| `other_cost` | Other costs |
| `target_sales` | Sales target |

Monetary values appear to be in Korean won (KRW).

## Getting Started

```bash
git clone https://github.com/integer-1/isensfb.git
cd isensfb
```

_TODO: Add requirements, installation steps, and how to run the project._

## Usage

_TODO: Add usage examples._

## License

_TODO: Choose a license._

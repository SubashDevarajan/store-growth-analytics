# Store growth analytics

Where does an online store lose its customers, do they come back, and does emailing them work?
This project answers those questions with SQL and Python on public data, shows the answers in a
dashboard, and lets you ask your own questions in plain English.

![Funnel page of the dashboard](docs/funnel.png)

## What the data says

**Store visits** (Google Merchandise Store, 4.3 million events, November 2020 to January 2021)

| Question | Answer |
|---|---|
| Where do visits drop out? | Only 21% of visits look at a product. Of those, 29% reach the cart. After that, 45% start checkout, 67% of those add payment, and 73% of those buy. |
| Who buys? | Returning visitors convert at 3.10%, new ones at 0.68%. Mobile (1.39%) and desktop (1.32%) are nearly the same. |
| Do visitors come back? | 2.1% of new visitors return 7 to 13 days after their first visit. |
| Why was January revenue 63% lower than December? | Fewer orders per visit explains $68,040 of the $94,818 drop. Fewer visits explains $17,390 and smaller orders $9,388. |

**Email test** (a different retailer, 64,000 customers split at random into three groups)

| | Extra spend per 1,000 customers | 95% interval |
|---|---|---|
| Men's email | $770 | $485 to $1,055 |
| Women's email | $424 | $169 to $680 |

![Email test page of the dashboard](docs/email-test.png)

The women's email barely moved customers who had only bought men's products: +1.1 percentage points
in visits, against +7.4 points for customers who had only bought women's products.

**What I would do**

1. Look at the product and cart pages before the checkout. That is where most visits are lost.
2. Do not spend on a mobile redesign to lift conversion. Mobile already converts as well as desktop.
3. Send the men's email widely. Send the women's email to customers who have bought women's products,
   and confirm that rule with a new test.

## Problems found in the data

Each of these would have changed an answer.

- **Add-to-cart events are missing or patchy before 26 November.** Using all dates, 41% of purchases
  appear to skip the cart. The funnel uses 26 November onwards.
- **Most purchases after 25 January have zero revenue.** Revenue comparisons stop on that day.
- **Purchase events fire more than once.** 5,692 events are 5,298 orders.
- **5% of visitors were known before the data starts.** They are kept out of the retention groups.
- **Recent groups have not had time to return.** A retention cell is shown only once every visitor in
  the group has had the full week.

## Run it

You need Python 3.13. The finished tables are in the repository, so the dashboard opens without a download.

```bash
make setup
make app
```

Other commands: `make test` runs the tests, `make data` downloads the raw files (1.8 GB) and rebuilds
every table, and `make experiment` repeats the email analysis.

## How it is built

```
raw events  ->  sql/models      clean tables: users, sessions, orders
                sql/analysis    funnel, segments, retention, revenue drivers
raw emails  ->  experiment      test analysis
                assistant       question to SQL, with checks
                app.py          dashboard
```

- **SQL on DuckDB**, which runs on a laptop. The build stops if any of five data checks fails.
- **The email test** checks that the split was fair, compares each email with no email (z-test for
  rates, Welch's t-test for spend), confirms the spend result with a bootstrap, and corrects for
  making six comparisons.
- **70 tests.** Some build the tables from a tiny file with known answers. Others simulate tests with
  no real effect and confirm that about 5% of them come out as false alarms.

## The question assistant

A small open model (Qwen2.5-Coder 7B) runs on your own machine through Ollama. It writes the SQL, and the
database produces the numbers. The model is not trusted to be safe or right:

1. The SQL is parsed. Only one `SELECT` over four named tables is allowed.
2. The database is locked, so it cannot read files or reach the network even if step 1 misses something.
3. Queries stop after 10 seconds and 1,000 rows.
4. The answer carries a warning when it uses revenue or cart numbers from the broken dates.
5. If the data cannot answer the question, the assistant should say so.

To use it, install [Ollama](https://ollama.com) and run `ollama pull qwen2.5-coder:7b` once. It is free and nothing
leaves your laptop. Without it, the page still shows saved examples with their reference SQL.

`make eval` scores the assistant on 22 questions. **It got 17 right**: 13 of the 18 with a reference answer,
and it declined all 4 that the data cannot answer. All five mistakes were queries that ran without an error
but measured the wrong thing, such as working out a conversion rate from buying visits only. That is why the
page always shows the SQL, and why it now warns about any rate of 100% or more.
Every answer is in `assistant/eval_results.json`.

## Limits

- The store data is a public sample that Google altered to protect privacy, and it covers three months.
  It cannot separate the holiday season from a lasting change.
- Visitors are counted by browser cookie. One person on two devices counts as two, so true retention is probably higher.
- The email test was published in 2008. The method carries over better than the numbers do.
- The test data came without a written plan, so I chose the main measure and the comparisons. The split
  by past purchases is exploratory.

## Data

- [Google Analytics 4 sample](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset),
  from the [flattened public copy](https://huggingface.co/datasets/gizdevans/ga4-bq-flattened-data) on Hugging Face.
- Kevin Hillstrom's MineThatData email experiment. It is downloaded, not included.

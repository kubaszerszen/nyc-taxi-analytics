-- 1.Count of trips per day of name and hour
SELECT COUNT(*), dt.day_name, dt.hour FROM fact_trips AS ft
INNER JOIN dim_datetime AS dt
ON ft.tpep_pickup_datetime = dt.datetime_id
GROUP BY dt.day_name,dt.hour
ORDER BY COUNT(*) DESC
LIMIT 10;

-- 2. Checking count of days in December

SELECT dt.day_name, COUNT(DISTINCT dt.date) FROM fact_trips AS ft
INNER JOIN dim_datetime AS dt
ON dt.datetime_id = ft.tpep_pickup_datetime
GROUP BY dt.day_name
ORDER BY COUNT(DISTINCT dt.date) DESC
-- There is 1 more day in December 2025 for Monday, Tuesday and Wednesday so calculating mean is essential


SELECT dt.day_name,
       COUNT(*) AS trips,
       COUNT(DISTINCT dt.date) AS days,
       ROUND(COUNT(*)/ COUNT(DISTINCT dt.date), 2)::numeric AS avg_trips_a_day
FROM fact_trips AS ft
INNER JOIN dim_datetime AS dt
ON dt.datetime_id = ft.tpep_pickup_datetime
GROUP BY dt.day_name, dt.day_of_week
ORDER BY dt.day_of_week

-- 3. Average trips per day by hour: weekdays vs weekends.
SELECT hour,
       dt.is_weekend,
       COUNT(DISTINCT dt.date) AS days,
       ROUND(COUNT(*)::numeric / COUNT(DISTINCT dt.date), 0) AS trips_per_hour
FROM fact_trips AS ft
INNER JOIN dim_datetime AS dt
ON ft.tpep_pickup_datetime = dt.datetime_id
GROUP BY hour, dt.is_weekend;

-- 4. Top 10 pickup zones by number of trips

SELECT COUNT(*) AS trips,
       lt.borough, lt.zone
    FROM fact_trips AS ft
INNER JOIN dim_location AS lt
ON ft.pulocationid = lt.locationid
GROUP BY lt.locationid,lt.borough,lt.zone
ORDER BY COUNT(*) DESC
LIMIT 10;

-- 5.AVG tip per each payment type

SELECT pt.payment_type_name,
       COUNT(*) AS trips,
       ROUND(AVG(tip_amount),2 ) AS avg_tip
       FROM fact_trips AS ft
INNER JOIN dim_payment AS pt
ON ft.payment_type = pt.payment_type
GROUP BY pt.payment_type_name;

-- 6. Share of credit card trips with a zero tip

SELECT (COUNT(*) FILTER ( WHERE tip_amount = 0)) AS tips0_count,
        (COUNT(*) FILTER ( WHERE tip_amount = 0)::numeric * 100) /(COUNT(*)) AS perc_tips0_all FROM fact_trips AS ft
INNER JOIN dim_payment AS pt
ON ft.payment_type = pt.payment_type
WHERE pt.payment_type = 1;

-- 7. Top 10 routes (pickup zone -> dropoff zone) with average distance and fare

SELECT lt.zone, lt2.zone,
       COUNT(*) AS trips,
       ROUND(AVG(trip_distance),2) AS avg_trip_distance,
       ROUND(AVG(fare_amount),2) AS avg_fare
       FROM fact_trips AS ft
INNER JOIN dim_location AS lt
ON ft.pulocationid = lt.locationid
INNER JOIN dim_location AS lt2
       ON ft.dolocationid = lt2.locationid
GROUP BY lt.zone, lt2.zone
ORDER BY COUNT(*) DESC
LIMIT 10;

-- 8. Daily trips and day-over-day % change

with daily AS
    (SELECT dt.date, COUNT(*) AS count_of_trips FROM fact_trips AS ft
INNER JOIN dim_datetime AS dt
ON ft.tpep_pickup_datetime = dt.datetime_id
GROUP BY dt.date)

SELECT daily.date, daily.count_of_trips, LAG(daily.count_of_trips) OVER(ORDER BY daily.date) AS prev_trips,
       ROUND(((daily.count_of_trips -  LAG(daily.count_of_trips) OVER(ORDER BY daily.date)::numeric)*100)/ LAG(daily.count_of_trips) OVER(ORDER BY daily.date),1) AS perc_change
FROM daily
ORDER BY daily.date
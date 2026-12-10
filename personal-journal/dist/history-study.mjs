import { canonicalValue, measures } from "./journal.mjs";

const DAY_MS = 86400000;
const WARMUP = 5;
const MIN_SCORED = 3;
const MAX_GAP_DAYS = 7;

function datesInOrder(panels) {
  const byDate = new Map();
  for (const panel of panels) {
    // A date with multiple draws has no reliable collection order.
    byDate.set(panel.date, byDate.has(panel.date) ? null : panel);
  }
  return [...byDate.keys()].sort().map(date => ({
    day: Date.parse(date + "T00:00:00Z") / DAY_MS,
    values: byDate.get(date)?.values,
  }));
}

function scoreCount(dates, key) {
  const values = dates.map(date => canonicalValue(key, date.values?.[key]));
  let observed = 0, meanX = 0, meanY = 0, sumXX = 0, sumXY = 0;
  let scored = 0, modelError = 0, repeatError = 0;
  for (let i = 2; i < dates.length; i++) {
    const prior = values[i - 2], current = values[i - 1], next = values[i];
    const priorGap = dates[i - 1].day - dates[i - 2].day;
    const nextGap = dates[i].day - dates[i - 1].day;
    if (prior === null || current === null || next === null ||
        priorGap > MAX_GAP_DAYS || nextGap > MAX_GAP_DAYS) continue;
    const x = (current - prior) / priorGap;
    if (observed >= WARMUP) {
      // Ridge with a training-standardised feature, an intercept and penalty 1.
      const slope = sumXX > 0 ? (sumXY / sumXX) * observed / (observed + 1) : 0;
      const prediction = Math.max(0, current + meanY + slope * (x - meanX));
      modelError += Math.abs(prediction - next);
      repeatError += Math.abs(current - next);
      scored++;
    }
    // The next measurement only enters the fitted model after scoring this forecast.
    const y = next - current;
    observed++;
    const dx = x - meanX;
    meanX += dx / observed;
    meanY += (y - meanY) / observed;
    sumXX += dx * (x - meanX);
    sumXY += dx * (y - meanY);
  }
  return {
    key, scored,
    modelMae: scored >= MIN_SCORED ? modelError / scored : null,
    repeatMae: scored >= MIN_SCORED ? repeatError / scored : null,
  };
}

export function backtestHistory(panels) {
  const dates = datesInOrder(panels);
  return measures.map(({key}) => scoreCount(dates, key));
}

export function fictionalHistory() {
  const start = Date.UTC(2025, 0, 1);
  return Array.from({length: 18}, (_, i) => {
    const ripple = Math.sin(i * 0.76);
    const reading = (value, unit) => ({value: String(value), unit});
    return {
      date: new Date(start + 2 * i * DAY_MS).toISOString().slice(0, 10),
      values: {
        hb: reading(Math.round(128 + i * 0.65 + 4 * ripple), "g/L"),
        wbc: reading((6.4 + 0.9 * Math.cos(i * 1.7)).toFixed(2), "×10⁹/L"),
        n: reading((3.7 + 0.32 * ripple).toFixed(2), "×10⁹/L"),
        plt: reading(Math.round(225 + 0.7 * i + 13 * Math.sin(i * 2.3)), "×10⁹/L"),
      },
    };
  });
}

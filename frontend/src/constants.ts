import type { Task } from './types';

interface Option<T extends string> {
  value: T;
  label: string;
}

export const TASK_OWNERS: ReadonlyArray<Option<string>> = [
  { value: 'ceo', label: 'CEO' },
  { value: 'product', label: 'Product' },
  { value: 'engineering', label: 'Engineering' },
  { value: 'ops', label: 'Operations' },
  { value: 'finance', label: 'Finance' },
  { value: 'growth', label: 'Growth' },
  { value: 'founder', label: 'Founder' },
];

export const TASK_STATUSES: ReadonlyArray<Option<Task['status']>> = [
  { value: 'assigned', label: 'Assigned' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'blocked', label: 'Blocked' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
];

export const TASK_PRIORITIES: ReadonlyArray<Option<Task['priority']>> = [
  { value: 'critical', label: 'Critical' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
];

/** Narrows a `<select>` value back to its option type. */
export function pickOption<T extends string>(options: ReadonlyArray<Option<T>>, raw: string): T | undefined {
  return options.find((o) => o.value === raw)?.value;
}

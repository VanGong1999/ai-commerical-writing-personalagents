/** Assemble resource clients once; duplicate names are an error, never last-wins. */
type Intersection<T> = (T extends unknown ? (value: T) => void : never) extends
  (value: infer I) => void ? I : never;

export function assembleApiClients<const T extends readonly object[]>(...groups: T): Intersection<T[number]> {
  const result: Record<string, unknown> = {};
  for (const group of groups) {
    for (const [name, value] of Object.entries(group)) {
      if (Object.hasOwn(result, name)) throw new Error(`Duplicate API method: ${name}`);
      Object.defineProperty(result, name, { value, enumerable: true, writable: true, configurable: true });
    }
  }
  return result as Intersection<T[number]>;
}

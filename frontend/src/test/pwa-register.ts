// Resolution target for the virtual Vite module; individual tests supply its behavior.
export function useRegisterSW(): never {
  throw new Error('Mock the PWA registration in lifecycle tests.');
}

// `showDirectoryPicker` aún no está en las definiciones DOM de TypeScript; el
// test de /developer lo sustituye para simular el diálogo rechazado.
interface Window {
  showDirectoryPicker?: () => Promise<unknown>;
}

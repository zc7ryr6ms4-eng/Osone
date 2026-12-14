declare module "*.css";
declare module "*.mp3" {
  const src: string;
  export default src;
}
interface ImportMeta {
  glob<T = unknown>(
    pattern: string | string[],
    options?: { eager?: boolean; import?: string },
  ): Record<string, T>;
}

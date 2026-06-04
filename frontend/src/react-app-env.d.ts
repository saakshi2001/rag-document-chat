/// <reference types="vite/client" />

declare module '*.css'

declare namespace JSX {
  interface IntrinsicElements {
    [elemName: string]: any
  }
}

import axios, { type AxiosError, type AxiosRequestConfig } from 'axios'

// Die Pfade in der Spec enthalten bereits "/api", daher keine baseURL nötig.
export const AXIOS_INSTANCE = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '',
  withCredentials: true, // Session-Cookie mitsenden
})

// Mutator für orval: liefert direkt die Response-Daten zurück.
export const customInstance = <T>(
  config: AxiosRequestConfig,
  options?: AxiosRequestConfig,
): Promise<T> => AXIOS_INSTANCE({ ...config, ...options }).then(({ data }) => data)

export type ErrorType<Error> = AxiosError<Error>
export type BodyType<BodyData> = BodyData

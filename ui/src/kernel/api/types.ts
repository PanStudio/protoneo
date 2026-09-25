// Type helpers over the generated `paths` interface. Everything is derived from
// paths and operations rather than from component schema names, so
// regenerating schema.d.ts from the server's OpenAPI keeps these working even
// when the server names its schemas differently.
import type { paths } from './schema'

export type HttpMethod = 'get' | 'post' | 'put' | 'delete' | 'patch'

/** Paths that define an operation for method M. */
export type PathsWith<M extends HttpMethod> = {
  [P in keyof paths]: paths[P] extends { [K in M]: infer O } ? ([O] extends [never] ? never : P) : never
}[keyof paths]

export type Operation<M extends HttpMethod, P extends PathsWith<M>> = paths[P] extends { [K in M]: infer O }
  ? O
  : never

type Params<O> = O extends { parameters: infer X } ? X : never

export type PathParams<O> = Params<O> extends { path: infer X } ? ([X] extends [never] ? never : X) : never

export type QueryParams<O> = Params<O> extends { query?: infer X } ? ([X] extends [never] ? never : X) : never

export type JsonBody<O> = O extends { requestBody?: { content: { 'application/json': infer B } } } ? B : never

type SuccessCode = 200 | 201 | 202 | 204

type ContentOf<R> = R extends { content: infer C }
  ? C extends { 'application/json': infer B }
    ? B
    : C[keyof C]
  : undefined

/** Body of the 2xx responses of an operation. A response with no content maps to undefined. */
export type SuccessBody<O> = O extends { responses: infer R }
  ? { [K in keyof R & SuccessCode]: ContentOf<R[K]> }[keyof R & SuccessCode]
  : never

export type ResponseOf<M extends HttpMethod, P extends PathsWith<M>> = SuccessBody<Operation<M, P>>

type PathOption<O> = [PathParams<O>] extends [never] ? { path?: undefined } : { path: PathParams<O> }
type QueryOption<O> = [QueryParams<O>] extends [never] ? { query?: undefined } : { query?: QueryParams<O> }

export type RequestOptions<O> = PathOption<O> &
  QueryOption<O> & {
    signal?: AbortSignal
  }

export type JsonRequestOptions<O> = RequestOptions<O> & { body?: JsonBody<O> }

/** Options are optional exactly when the operation has no path parameters. */
export type OptionsArg<O, Opts> = [PathParams<O>] extends [never] ? [options?: Opts] : [options: Opts]

// Resource types the kernel shell uses today. Later slices add their own.
export type AppManifest = ResponseOf<'get', '/api/v1/apps'>['items'][number]
export type UIPlugin = NonNullable<AppManifest['ui']>
export type Health = ResponseOf<'get', '/api/v1/health'>

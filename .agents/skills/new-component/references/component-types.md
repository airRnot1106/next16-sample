# Component Types in Next.js 16

## Server Component (default)

No directive needed. All components are Server Components by default.

**Use when:**

- Fetching data from DB or API (with caching or at request time)
- Using server secrets (API keys, tokens)
- No interactivity required

**Cannot use:**

- `useState`, `useEffect`, `useReducer`, or any other hooks
- Browser APIs (`localStorage`, `window`, etc.)
- Event handlers (`onClick`, `onChange`, etc.)

```tsx
import { type FC } from 'react';

type UserCardProps = { id: string };

export const UserCard: FC<UserCardProps> = async ({ id }) => {
  const user = await db.user.findUnique({ where: { id } });
  return <div>{user?.name}</div>;
};
```

---

## Client Component

Add `'use client'` at the top of the file (above all imports).

**Use when:**

- State (`useState`, `useReducer`)
- Event handlers (`onClick`, `onChange`, etc.)
- Lifecycle effects (`useEffect`)
- Browser APIs (`localStorage`, `window`, `navigator`, etc.)
- Custom hooks that use any of the above

**Important:** `'use client'` marks a module boundary. All imports within that file and all child components become part of the client bundle — keep the boundary as deep in the tree as possible to minimize bundle size.

```tsx
'use client';

import { type FC, useState } from 'react';

type CounterProps = { initialCount: number };

export const Counter: FC<CounterProps> = ({ initialCount }) => {
  const [count, setCount] = useState(initialCount);
  return <button onClick={() => setCount((c) => c + 1)}>{count}</button>;
};
```

---

## Cache Component (`'use cache'`)

Add `'use cache'` as the first statement inside the function body. Requires `cacheComponents: true` in `next.config.ts`.

**Use when:**

- Data is shared across users (not personalized)
- Data doesn't change on every request
- The component renders the same output for the same inputs

**APIs:**

- `cacheLife(profile)` — set TTL profile (`'seconds'`, `'minutes'`, `'hours'`, `'days'`, `'weeks'`, `'max'`)
- `cacheTag(tag)` — tag for on-demand revalidation via `revalidateTag(tag)`

The cached component is included in the **static shell** (prerendered at build/revalidation time).

```tsx
import { type FC } from 'react';
import { cacheLife, cacheTag } from 'next/cache';

type BlogPostsProps = { category: string };

export const BlogPosts: FC<BlogPostsProps> = async ({ category }) => {
  'use cache';
  cacheLife('hours');
  cacheTag(`posts-${category}`);

  const posts = await fetchPosts(category);
  return (
    <ul>
      {posts.map((p) => (
        <li key={p.id}>{p.title}</li>
      ))}
    </ul>
  );
};
```

---

## Static Shell vs Dynamic Contents

### Static Shell

Content that is prerendered and served instantly:

- Pure Server Components with no runtime data access
- Cache Components (`'use cache'`)
- Fallback UI inside `<Suspense>`

### Dynamic Contents (streamed at request time)

Content that accesses runtime APIs and must stream in:

- `cookies()`, `headers()`, `searchParams`, `params` (dynamic routes)
- Non-cached async data fetches

**Rule:** Wrap any component that accesses runtime APIs in `<Suspense>`. Next.js 16 raises an `Uncached data was accessed outside of <Suspense>` error otherwise.

```tsx
import { Suspense } from 'react';
import { cookies } from 'next/headers';
import { type FC } from 'react';

// Dynamic — reads cookies at request time
const UserGreeting: FC = async () => {
  const theme = (await cookies()).get('theme')?.value ?? 'light';
  return <p>Theme: {theme}</p>;
};

// Page — static shell with dynamic slot
export default function Page() {
  return (
    <>
      <h1>Dashboard</h1> {/* static */}
      <StatsSummary /> {/* 'use cache' — static */}
      <Suspense fallback={<p>Loading...</p>}>
        <UserGreeting /> {/* streams at request time */}
      </Suspense>
    </>
  );
}
```

---

## Passing Server Components into Client Components

Server Components can be passed as `children` or props to Client Components. They are rendered on the server before the Client Component hydrates.

```tsx
// modal.tsx — Client Component
'use client';
import { type FC, type ReactNode, useState } from 'react';

type ModalProps = { children: ReactNode };

export const Modal: FC<ModalProps> = ({ children }) => {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Open</button>
      {open && <div>{children}</div>}
    </>
  );
};

// page.tsx — Server Component
import { Modal } from './modal';
import { Cart } from './cart'; // Server Component

export default function Page() {
  return (
    <Modal>
      <Cart /> {/* rendered on server, passed as prop */}
    </Modal>
  );
}
```

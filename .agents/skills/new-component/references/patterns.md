# Component Implementation Patterns

## 1. Pure Server Component (no data)

```tsx
import { type FC } from 'react';

type PageHeaderProps = {
  title: string;
  description?: string;
};

export const PageHeader: FC<PageHeaderProps> = ({ title, description }) => {
  return (
    <header className="mb-8">
      <h1 className="text-3xl font-bold">{title}</h1>
      {description && <p className="text-zinc-600">{description}</p>}
    </header>
  );
};
```

---

## 2. Async Server Component (dynamic, uncached)

Wrap the call site in `<Suspense>` — do not add `'use cache'`.

```tsx
// user-greeting.tsx
import { type FC } from 'react';
import { cookies } from 'next/headers';

export const UserGreeting: FC = async () => {
  const name = (await cookies()).get('username')?.value ?? 'Guest';
  return <p>Hello, {name}</p>;
};

// page.tsx
import { Suspense } from 'react';
import { UserGreeting } from './user-greeting';

export default function Page() {
  return (
    <Suspense fallback={<p>Loading...</p>}>
      <UserGreeting />
    </Suspense>
  );
}
```

---

## 3. Cache Component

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

## 4. Client Component

```tsx
'use client';

import { type FC, useState } from 'react';

type LikeButtonProps = {
  initialLikes: number;
};

export const LikeButton: FC<LikeButtonProps> = ({ initialLikes }) => {
  const [likes, setLikes] = useState(initialLikes);
  return <button onClick={() => setLikes((l) => l + 1)}>{likes} likes</button>;
};
```

---

## 5. Full Page: Static Shell + Dynamic Contents

```tsx
// app/blog/page.tsx
import { Suspense } from 'react';
import { PageHeader } from '@/components/page-header';
import { BlogPosts } from '@/components/blog-posts'; // 'use cache'
import { UserGreeting } from '@/components/user-greeting'; // dynamic

export default function Page() {
  return (
    <>
      {/* Static shell — rendered at build/revalidation time */}
      <PageHeader title="Blog" />

      {/* Cache Component — also part of static shell */}
      <BlogPosts category="tech" />

      {/* Dynamic — streams at request time */}
      <Suspense fallback={<p>Loading...</p>}>
        <UserGreeting />
      </Suspense>
    </>
  );
}
```

---

## 6. Pass Server Component into Client Component (children pattern)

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
      {open && <div role="dialog">{children}</div>}
    </>
  );
};

// page.tsx — Server Component
import { Modal } from '@/components/modal';
import { CartSummary } from '@/components/cart-summary'; // Server Component

export default function Page() {
  return (
    <Modal>
      <CartSummary /> {/* rendered on server, passed as RSC payload */}
    </Modal>
  );
}
```

---

## 7. Compound Component (avoid boolean props)

Instead of `<Card highlighted footer="..." />`, use composition:

```tsx
// card.tsx
'use client';

import { type FC, type ReactNode } from 'react';

type CardProps = { children: ReactNode };
type CardHeaderProps = { children: ReactNode };
type CardBodyProps = { children: ReactNode };
type CardFooterProps = { children: ReactNode };

export const Card: FC<CardProps> = ({ children }) => (
  <div className="rounded-lg border">{children}</div>
);
export const CardHeader: FC<CardHeaderProps> = ({ children }) => (
  <div className="border-b px-4 py-2 font-semibold">{children}</div>
);
export const CardBody: FC<CardBodyProps> = ({ children }) => <div className="p-4">{children}</div>;
export const CardFooter: FC<CardFooterProps> = ({ children }) => (
  <div className="border-t px-4 py-2">{children}</div>
);

// Usage
// <Card>
//   <CardHeader>Title</CardHeader>
//   <CardBody>Content</CardBody>
//   <CardFooter>Actions</CardFooter>
// </Card>
```

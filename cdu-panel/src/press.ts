import type { KeyboardEvent } from 'react';

export function press(fn: () => void, label: string) {
  return {
    role: 'button',
    tabIndex: 0,
    'aria-label': label,
    onClick: fn,
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key === 'Enter') {
        fn();
      }
    },
  };
}

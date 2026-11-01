'use client';

import { useState, useEffect } from 'react';
import { toPersianDigits, parseDate } from '@/lib/utils';

interface LiveTimerProps {
  startTime: string;
  className?: string;
  showSeconds?: boolean;
}

export default function LiveTimer({ startTime, className = '', showSeconds = true }: LiveTimerProps) {
  const [elapsed, setElapsed] = useState({ hours: 0, minutes: 0, seconds: 0 });

  useEffect(() => {
    if (!startTime) return;

    function update() {
      const start = parseDate(startTime).getTime();
      const now = new Date().getTime();
      const diffSec = Math.max(0, Math.floor((now - start) / 1000));

      const hours = Math.floor(diffSec / 3600);
      const minutes = Math.floor((diffSec % 3600) / 60);
      const seconds = diffSec % 60;

      setElapsed({ hours, minutes, seconds });
    }

    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, [startTime]);

  const pad = (num: number) => String(num).padStart(2, '0');

  const timeStr = showSeconds
    ? `${pad(elapsed.hours)}:${pad(elapsed.minutes)}:${pad(elapsed.seconds)}`
    : `${pad(elapsed.hours)}:${pad(elapsed.minutes)}`;

  return (
    <span className={`font-mono font-bold tracking-wider ${className}`} dir="ltr">
      {toPersianDigits(timeStr)}
    </span>
  );
}

import React from 'react';

const rings = Array.from({ length: 64 }, (_, i) => {
  const angle = i * Math.PI / 32;
  return <ellipse key={i} rx={68 + 8 * Math.sin(angle * 3)} ry="39"
    cx={12 * Math.sin(angle)} cy={14 * Math.cos(angle * 2)}
    transform={`rotate(${i * 5.625})`}/>;
});

export default function NovaOrb() {
  return <svg className="nova-orb" aria-hidden="true" viewBox="-100 -100 200 200">
    <defs>
      <linearGradient id="spectrum" x1="0" y1="0" x2="1" y2="0.7" gradientUnits="objectBoundingBox">
        <stop stopColor="#56eaff"/>
        <stop offset=".45" stopColor="#738eff"/>
        <stop offset="1" stopColor="#e799ff"/>
      </linearGradient>
    </defs>
    <g fill="none" stroke="url(#spectrum)" strokeWidth=".85" opacity=".88">{rings}</g>
    <path fill="white" d="M0 -15 Q2 -2 14 0 Q2 2 0 15 Q-2 2 -14 0 Q-2 -2 0 -15"/>
  </svg>;
}

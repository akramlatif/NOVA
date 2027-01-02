import React from 'react';

const rays = Array.from({ length: 120 }, (_, i) =>
  <path key={i} transform={`rotate(${i * 3})`} d={i % 5 ? 'M0 -131v3' : 'M0 -134v9'}/>);

const waves = Array.from({ length: 19 }, (_, i) => {
  const y = (i - 9) * 6;
  return <path key={i} d={`M-360 ${y / 3} C-270 ${-118 + y},-220 ${145 - y},-110 0
    S210 ${-128 + y},260 ${-y / 3} T390 ${y}`}/>;
});

export default function NovaOrb() {
  return <svg className="nova-orb" aria-hidden="true" viewBox="-330 -151 660 302">
    <defs>
      <radialGradient id="plasma">
        <stop stopColor="white"/><stop offset=".065" stopColor="#caffff"/>
        <stop offset=".16" stopColor="#21ecff"/><stop offset=".36" stopColor="#057fca"/>
        <stop offset=".67" stopColor="#082e61"/><stop offset="1" stopColor="#03101e"/>
      </radialGradient>
      <linearGradient id="signal">
        <stop stopColor="#00daff" stopOpacity="0"/><stop offset=".28" stopColor="#00daff"/>
        <stop offset=".7" stopColor="#7c8fff"/><stop offset="1" stopColor="#aa76ff" stopOpacity="0"/>
      </linearGradient>
    </defs>
    <g fill="none" stroke="url(#signal)" strokeDasharray="1 4" strokeLinecap="round" opacity=".8">{waves}</g>
    <circle r="118" fill="#051628" stroke="#185578"/>
    <circle r="90" fill="url(#plasma)"/>
    <g fill="none" stroke="#55defe">
      <g opacity=".7">{rays}</g>
      {[24, 38, 66, 84, 94, 108, 122, 144].map(r =>
        <circle key={r} r={r} opacity=".45" strokeWidth=".75"/>)}
      <g className="rotor">
        <circle r="116" strokeWidth="4" pathLength="100" strokeDasharray="18 3 2 2"/>
        <circle r="102" strokeWidth="8" pathLength="100" strokeDasharray="1 .25" opacity=".42"/>
        <circle r="74" strokeWidth="2" pathLength="100" strokeDasharray="12 8"/>
      </g>
      <g className="rotor reverse">
        <circle r="91" strokeWidth="5" stroke="url(#signal)" pathLength="100" strokeDasharray="30 4 12 4"/>
        <circle r="52" strokeWidth="4" stroke="#afffff" pathLength="100" strokeDasharray="17 8"/>
        <circle r="44" strokeDasharray="1 3"/>
      </g>
      <path d="M-151 0H151 M0 -151V151" opacity=".45"/>
      <path stroke="white" d="M-76 0H76 M0 -76V76"/>
    </g>
  </svg>;
}

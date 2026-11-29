import React from 'react';
import { motion } from 'framer-motion';
import { FiExternalLink, FiFileText } from 'react-icons/fi';
import { uiAudio } from '../utils/audio';

const publications = [
  {
    title: 'Investigating Composite Modeling in Multi-Objective Bayesian Optimization for Scientific Design',
    authors: ['Ricky Ye', 'Sahas Goli', 'Muhammad Ali', 'Poompol Buathong', 'Peter I. Frazier'],
    venue: 'AI4Mat Workshop @ NeurIPS 2026',
    note: 'Co-first author',
    date: 'Nov 2026',
    summary:
      'Scientific design often balances competing objectives that are expensive to evaluate. In many settings, tunable inputs map to observable intermediate responses that are combined through known functions into the final objectives. We study when learning from those intermediate responses (composite modeling) helps multi-objective Bayesian optimization. We first establish single-objective conditions under which intermediate observations add no predictive information beyond objective values, then run controlled experiments with four MOBO methods across eight synthetic and application-inspired scientific-design benchmarks. Both lines of evidence show composite modeling helps most when the outer function is non-bijective and non-affine.',
    contributions: [
      'Designed a three-arm experiment to disentangle outer-function knowledge from intermediate observations.',
      'Developed a latent-variable GP surrogate using elliptical slice sampling and custom Metropolis moves, validated against exact posteriors from enumerated preimage assignments (under 0.01 maximum error).',
      'Ported archived PyTorch/BoTorch codebases and ran 1,000+ optimization runs on a multi-GPU SLURM cluster.',
    ],
    tags: ['Bayesian Optimization', 'Gaussian Processes', 'MCMC', 'BoTorch', 'PyTorch'],
    links: [
      { label: 'arXiv', href: 'https://arxiv.org/abs/2611.13565', icon: FiExternalLink },
      { label: 'PDF', href: 'https://arxiv.org/pdf/2611.13565', icon: FiFileText },
    ],
  },
];

const Publications = () => {
  const headerReveal = {
    hidden: { y: '120%', rotate: 2 },
    show: { y: '0%', rotate: 0, transition: { duration: 0.8, ease: [0.16, 1, 0.3, 1] } },
  };

  return (
    <section id="publications" className="py-24 border-t border-white/10">
      <div className="flex items-center mb-12 overflow-hidden py-2">
        <motion.div
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.1 }}
          className="flex items-center w-full"
        >
          <motion.h2 variants={headerReveal} className="text-3xl font-bold text-white mr-6 flex items-center">
            <span className="text-primary text-2xl mr-2">02.</span> Publications
          </motion.h2>
          <motion.div
            initial={{ scaleX: 0 }}
            whileInView={{ scaleX: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 1.2, ease: [0.16, 1, 0.3, 1], delay: 0.2 }}
            className="h-px bg-white/10 flex-grow max-w-sm origin-left"
          ></motion.div>
        </motion.div>
      </div>

      <div className="space-y-8">
        {publications.map((pub, index) => (
          <motion.article
            key={index}
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.2 }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1], delay: index * 0.1 }}
            className="bg-darkCard rounded-xl p-8 border border-white/10 hover:border-primary/50 transition-colors shadow-lg"
          >
            <div className="flex flex-wrap items-center gap-3 mb-3">
              <span className="px-2 py-0.5 rounded text-xs font-mono bg-primary/20 text-primary border border-primary/30">
                {pub.venue}
              </span>
              {pub.note && (
                <span className="px-2 py-0.5 rounded text-xs font-mono bg-secondary/20 text-secondary border border-secondary/30">
                  {pub.note}
                </span>
              )}
              <span className="text-sm text-gray-400 font-mono">{pub.date}</span>
            </div>

            <h3 className="text-2xl font-bold text-gray-200 mb-2">
              <a href={pub.links[0].href} target="_blank" rel="noopener noreferrer" className="hover:text-primary transition-colors">
                {pub.title}
              </a>
            </h3>

            <p className="text-sm text-gray-400 mb-4">
              {pub.authors.map((a, i) => (
                <span key={i}>
                  {a === 'Muhammad Ali' ? <strong className="text-white">{a}</strong> : a}
                  {i < pub.authors.length - 1 ? ', ' : ''}
                </span>
              ))}
            </p>

            <p className="text-gray-400 text-sm md:text-base leading-relaxed mb-4">{pub.summary}</p>

            <h4 className="text-gray-200 font-medium mb-2">My contributions</h4>
            <ul className="text-gray-400 text-sm md:text-base space-y-2 mb-6">
              {pub.contributions.map((c, i) => (
                <li key={i} className="flex">
                  <span className="text-secondary mr-2 mt-1 px-1">▹</span>
                  <span>{c}</span>
                </li>
              ))}
            </ul>

            <div className="flex flex-wrap items-center justify-between gap-4">
              <ul className="flex flex-wrap gap-x-4 gap-y-2 text-xs font-mono text-secondary/80">
                {pub.tags.map((t, i) => (
                  <li key={i}>{t}</li>
                ))}
              </ul>
              <div className="flex gap-3">
                {pub.links.map(({ label, href, icon: Icon }) => (
                  <a
                    key={label}
                    href={href}
                    target="_blank"
                    rel="noopener noreferrer"
                    onMouseEnter={() => uiAudio.playPop()}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-md border border-primary/50 text-primary hover:bg-primary/10 transition-colors text-sm"
                  >
                    <Icon size={16} /> {label}
                  </a>
                ))}
              </div>
            </div>
          </motion.article>
        ))}
      </div>
    </section>
  );
};

export default Publications;

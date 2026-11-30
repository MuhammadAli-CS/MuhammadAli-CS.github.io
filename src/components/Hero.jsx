import React from 'react';
import { motion } from 'framer-motion';
import { Link } from 'react-scroll';
import { FiFileText, FiGithub, FiLinkedin, FiMail } from 'react-icons/fi';

const Hero = () => {
  const container = {
    hidden: { opacity: 0 },
    show: { opacity: 1, transition: { staggerChildren: 0.08, delayChildren: 0.1 } },
  };
  const item = {
    hidden: { opacity: 0, y: 12 },
    show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: 'easeOut' } },
  };

  return (
    <section id="hero" className="min-h-[85vh] flex flex-col justify-center pt-24">
      <motion.div variants={container} initial="hidden" animate="show" className="max-w-3xl">
        <motion.h1 variants={item} className="text-5xl sm:text-6xl font-bold tracking-tight text-white mb-4">
          Muhammad Ali
        </motion.h1>

        <motion.p variants={item} className="text-xl sm:text-2xl text-gray-300 mb-6">
          CS @ Cornell · ML research in Bayesian optimization · Software engineering
        </motion.p>

        <motion.p variants={item} className="text-gray-400 text-lg leading-relaxed mb-10 max-w-2xl">
          I'm a Computer Science undergraduate at Cornell (expected May 2028). I'm an ML Research Intern at the
          Artificial Intelligence Materials Institute and co-first author of an AI4Mat @ NeurIPS 2026 workshop paper.
          I like building ML systems and the software around them, and I'm looking for SWE and MLE internships.
        </motion.p>

        <motion.div variants={item} className="flex flex-wrap gap-3">
          <a
            href="https://arxiv.org/abs/2611.13565"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 px-5 py-3 rounded-md bg-primary text-background font-medium hover:opacity-90 transition-opacity"
          >
            <FiFileText /> Read the paper
          </a>
          <Link
            to="experience"
            smooth={true}
            duration={600}
            className="inline-flex items-center px-5 py-3 rounded-md border border-white/20 text-white font-medium hover:border-white/50 transition-colors cursor-pointer"
          >
            Experience
          </Link>
          <Link
            to="projects"
            smooth={true}
            duration={600}
            className="inline-flex items-center px-5 py-3 rounded-md border border-white/20 text-white font-medium hover:border-white/50 transition-colors cursor-pointer"
          >
            Projects
          </Link>
        </motion.div>

        <motion.div variants={item} className="flex gap-6 mt-10 text-gray-400">
          <a href="https://github.com/MuhammadAli-CS" target="_blank" rel="noopener noreferrer" aria-label="GitHub" className="hover:text-white transition-colors"><FiGithub size={22} /></a>
          <a href="https://linkedin.com/in/muhammadali-cornell" target="_blank" rel="noopener noreferrer" aria-label="LinkedIn" className="hover:text-white transition-colors"><FiLinkedin size={22} /></a>
          <a href="mailto:ma2379@cornell.edu" aria-label="Email" className="hover:text-white transition-colors"><FiMail size={22} /></a>
        </motion.div>
      </motion.div>
    </section>
  );
};

export default Hero;

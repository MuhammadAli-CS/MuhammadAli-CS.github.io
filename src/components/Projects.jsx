import React, { useRef } from 'react';
import { motion, useMotionValue, useSpring, useTransform } from 'framer-motion';
import { FiGithub, FiExternalLink } from 'react-icons/fi';
import { uiAudio } from '../utils/audio';

const TiltCard = ({ project, delay }) => {
  const ref = useRef(null);
  
  // Mouse Position relative to card
  const x = useMotionValue(0);
  const y = useMotionValue(0);

  // Smooth out the motion
  const mouseXSpring = useSpring(x, { stiffness: 300, damping: 30 });
  const mouseYSpring = useSpring(y, { stiffness: 300, damping: 30 });

  // Map mouse coordinates to rotation
  const rotateX = useTransform(mouseYSpring, [-0.5, 0.5], ["10deg", "-10deg"]);
  const rotateY = useTransform(mouseXSpring, [-0.5, 0.5], ["-10deg", "10deg"]);

  // Calculate Glare intensity/position
  const glareX = useTransform(mouseXSpring, [-0.5, 0.5], ["0%", "100%"]);
  const glareY = useTransform(mouseYSpring, [-0.5, 0.5], ["0%", "100%"]);

  const handleMouseMove = (e) => {
    if (!ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    const width = rect.width;
    const height = rect.height;
    
    // Normalize coordinates from -0.5 to 0.5
    const mouseX = (e.clientX - rect.left) / width - 0.5;
    const mouseY = (e.clientY - rect.top) / height - 0.5;
    
    x.set(mouseX);
    y.set(mouseY);
  };

  const handleMouseLeave = () => {
    x.set(0);
    y.set(0);
  };

  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: 50, scale: 0.95 }}
      whileInView={{ opacity: 1, y: 0, scale: 1 }}
      viewport={{ once: true, amount: 0.2 }}
      transition={{ delay, duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      onMouseEnter={() => uiAudio.playPop()}
      style={{
        rotateX,
        rotateY,
        transformStyle: "preserve-3d",
      }}
      className="bg-darkCard rounded-xl p-8 border border-white/10 hover:border-primary/50 transition-colors group flex flex-col h-full shadow-lg relative overflow-hidden"
    >
      {/* Glare Layer */}
      <motion.div
        className="absolute inset-0 pointer-events-none z-0 mix-blend-overlay opacity-0 group-hover:opacity-40 transition-opacity duration-300"
        style={{
          background: `radial-gradient(circle at center, rgba(255,255,255,0.8) 0%, transparent 60%)`,
          left: `calc(-50% + ${glareX.get()})`,
          top: `calc(-50% + ${glareY.get()})`,
          width: '200%',
          height: '200%'
        }}
      />
      
      {/* Magnetic Glow effect on hover */}
      <div className="absolute top-0 left-0 w-full h-full bg-gradient-to-br from-primary/10 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none z-0"></div>
      
      <div className="flex justify-between items-center mb-6 relative z-10" style={{ transform: "translateZ(30px)" }}>
        <div className="text-4xl text-primary font-bold opacity-30 group-hover:opacity-100 transition-opacity duration-500">
          {'</>'}
        </div>
        <div className="flex space-x-4">
          {project.live && (
            <a
              href={project.live}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Live demo"
              onMouseEnter={() => uiAudio.playPop()}
              className="text-gray-400 hover:text-white hover:-translate-y-1 transition-all duration-300"
            >
              <FiExternalLink size={22} />
            </a>
          )}
          <a
            href={project.github}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="GitHub repository"
            onMouseEnter={() => uiAudio.playPop()}
            className="text-gray-400 hover:text-white hover:-translate-y-1 transition-all duration-300"
          >
            <FiGithub size={22} />
          </a>
        </div>
      </div>

      <h3 className="text-2xl font-bold text-gray-200 group-hover:text-primary transition-colors duration-300 mb-3 relative z-10" style={{ transform: "translateZ(40px)" }}>
        {project.title}
      </h3>
      {project.date && (
        <p className="text-xs font-mono text-gray-500 mb-4 relative z-10" style={{ transform: "translateZ(30px)" }}>
          {project.date}
        </p>
      )}
      
      <div className="text-gray-400 text-sm leading-relaxed mb-6 flex-grow relative z-10" style={{ transform: "translateZ(20px)" }}>
        <p>{project.description}</p>
        {project.details && (
          <ul className="mt-4 space-y-2">
            {project.details.map((d, i) => (
              <li key={i} className="flex">
                <span className="text-secondary mr-2 mt-0.5">▹</span>
                <span>{d}</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <ul className="flex flex-wrap gap-x-4 gap-y-2 mt-auto text-xs font-mono text-secondary/80 relative z-10" style={{ transform: "translateZ(30px)" }}>
        {project.tags.map((tag, i) => (
          <li key={i}>{tag}</li>
        ))}
      </ul>
    </motion.div>
  );
};

const Projects = () => {
  const projects = [
    {
      title: 'High-Dimensional Bayesian Optimization',
      description:
        'Research extending MORBO with shape-adaptive trust regions — PCA-rotated, CMA-ES-adapted ellipsoids replacing isotropic hypercubes — improving hypervolume by ~15% on high-dimensional multi-objective benchmarks. Backed a co-first-author AI4Mat @ NeurIPS 2026 workshop paper, with 1,000+ optimization runs on a multi-GPU SLURM cluster.',
      date: 'Jun 2026 – Present · AI Materials Institute',
      tags: ['Bayesian Optimization', 'PyTorch', 'BoTorch', 'GPyTorch', 'CMA-ES', 'SLURM'],
      github: 'https://github.com/MuhammadAli-CS/MOBO-HighDim',
    },
    {
      title: 'Real-Time OCaml Text Editor',
      description:
        'A fully collaborative real-time text editor built from scratch, supporting simultaneous multi-client editing over asynchronous TCP networking with Lwt and a Bogue GUI.',
      details: [
        'Custom Operational Transformation logic keeps cursors consistent during concurrent inserts and deletes.',
        'Modular client-server architecture with strict .mli interfaces and enforced representation invariants.',
        'Synchronization test suite with >80% backend coverage using OUnit2 and bisect_ppx.',
      ],
      date: 'Oct 2025 – Dec 2025',
      tags: ['OCaml', 'Lwt', 'TCP Networking', 'Operational Transformation', 'Bogue'],
      github: 'https://github.com/MuhammadAli-CS/OcamlDocs',
    },
    {
      title: 'SCENTIENT',
      description:
        'AI-powered fragrance analysis: ML pipelines that predict odor descriptors (e.g. floral, woody) from molecular SMILES strings, plus a recommendation engine over 24,000+ real fragrances.',
      details: [
        'Featurized molecules with RDKit and Mordred, then reduced 1,800+ descriptors via correlation pruning and mutual-information feature selection before training Random Forest classifiers.',
        'Built personalized recommendations and fragrance "dupe" matching with TF-IDF, Sentence-BERT embeddings, contextual scent matching, and semantic retrieval.',
        'Designed and deployed a Streamlit web app for real-time recommendation and semantic search.',
      ],
      date: 'Jun 2025 – Present',
      tags: ['Python', 'Scikit-Learn', 'RDKit', 'Mordred', 'Sentence-BERT', 'TF-IDF', 'Streamlit'],
      github: 'https://github.com/MuhammadAli-CS/Scentient',
      live: 'https://scentient.streamlit.app/',
    },
    {
      title: 'Loan Approval Prediction',
      description:
        'Explored supervised machine learning models to predict loan approval outcomes. Conducted rigorous exploratory data analysis, handled one-hot encoding, feature selection via correlation heatmaps, and MinMax scaling. Evaluated SVM, Random Forest, and kNN models for classification.',
      tags: ['Python', 'Scikit-Learn', 'SVM', 'Random Forest', 'kNN', 'Data Analysis'],
      github: 'https://github.com/MuhammadAli-CS/loanApproval',
    }
  ];

  const headerReveal = {
    hidden: { y: "120%", rotate: 2 },
    show: { y: "0%", rotate: 0, transition: { duration: 0.8, ease: [0.16, 1, 0.3, 1] } }
  };

  return (
    <section id="projects" className="py-24 border-t border-white/10">
      <div className="flex items-center mb-16 overflow-hidden py-2">
        <motion.div
           initial="hidden"
           whileInView="show"
           viewport={{ once: true, amount: 0.1 }}
           className="flex items-center w-full"
        >
          <motion.h2 variants={headerReveal} className="text-3xl font-bold text-white mr-6 flex items-center">
            <span className="text-primary text-2xl mr-2">03.</span> Projects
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

      <div className="grid grid-cols-1 md:grid-cols-2 gap-8 relative">
        {projects.map((project, index) => (
          <div key={index} style={{ perspective: "1000px" }}>
            <TiltCard project={project} delay={index * 0.1} />
          </div>
        ))}
      </div>
    </section>
  );
};

export default Projects;

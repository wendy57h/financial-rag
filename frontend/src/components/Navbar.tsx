import { Link, useLocation } from 'react-router-dom';
import { FolderOpen, MessageSquare } from 'lucide-react';

export default function Navbar() {
  const location = useLocation();

  const navItems = [
    { path: '/files', label: '文件管理', icon: FolderOpen },
    { path: '/chat', label: '智能问答', icon: MessageSquare },
  ];

  return (
    <nav className="fixed top-0 left-0 right-0 z-50 bg-cream-canvas/90 backdrop-blur-md border-b border-border-grey">
      <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-3">
          <img
            src="/logo.png"
            alt="Logo"
            className="w-8 h-8 object-contain"
            style={{
              filter: 'brightness(0) saturate(100%) invert(18%) sepia(85%) saturate(2000%) hue-rotate(100deg) brightness(0.95)',
            }}
          />
          <span className="text-xl font-semibold text-forest-green tracking-tight">
            金融文档智能问答
          </span>
        </Link>
        <div className="flex items-center gap-2">
          {navItems.map((item) => {
            const isActive = location.pathname === item.path;
            return (
              <Link
                key={item.path}
                to={item.path}
                className={`
                  flex items-center gap-2 px-5 py-2 rounded-nav text-sm font-medium transition-all
                  ${isActive
                    ? 'bg-forest-green text-cream-canvas'
                    : 'text-dark-charcoal hover:bg-mint-kiss/50'
                  }
                `}
              >
                <item.icon className="w-4 h-4" />
                {item.label}
              </Link>
            );
          })}
        </div>
      </div>
    </nav>
  );
}

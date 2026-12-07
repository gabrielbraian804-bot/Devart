# Documentação: Página de Login com Efeito Vidro Fosco

Guia de referência do projeto de tela de login feito com HTML, CSS e JavaScript puros.

## 1. Visão geral

A página exibe um cartão de login sobre uma imagem de fundo (uma raposa na natureza). O cartão tem efeito de vidro fosco: ele é semitransparente e borra a imagem que está atrás dele. O projeto não usa bibliotecas nem frameworks.

## 2. Estrutura de arquivos

```
meu-projeto/
├── login.html     (página completa: HTML, CSS e JavaScript)
├── raposa.jpg     (imagem de fundo)
└── README.md      (esta documentação)
```

## 3. Como executar

1. Coloque `login.html` e `raposa.jpg` na mesma pasta.
2. Dê dois cliques em `login.html`. Ele abre no navegador.
3. Se a imagem não existir, a página mostra um gradiente verde-azulado como alternativa.

## 4. Estrutura HTML

| Elemento | Função |
| --- | --- |
| `<main class="card">` | Caixa principal do login |
| `<h1>` | Título da página |
| `<button class="btn-social">` | Botão de entrada pelo VK ID |
| `<form id="formLogin">` | Agrupa os campos e envia os dados |
| `<label for="...">` | Texto do campo; clicar nele seleciona o campo ligado pelo `id` |
| `<input type="text">` e `<input type="password">` | Campos de usuário e senha |
| `<input type="checkbox">` | Opção "Lembrar de mim" |
| `<button type="submit">` | Botão Entrar |

## 5. Estilos CSS principais

### 5.1 Imagem de fundo

```css
body {
  background: url("raposa.jpg") center / cover no-repeat fixed,
              linear-gradient(135deg, #8fcfa0, #4a9db5);
}
```

- `center` centraliza a imagem.
- `cover` faz a imagem preencher a tela toda.
- `fixed` mantém a imagem parada ao rolar a página.
- O gradiente depois da vírgula é o plano B.

### 5.2 Posição do cartão (Flexbox)

```css
body {
  display: flex;
  align-items: center;
  justify-content: flex-start;
}
```

Para centralizar o cartão na tela, troque `flex-start` por `center`.

### 5.3 Efeito vidro fosco

```css
.card {
  background: rgba(120, 180, 200, 0.55);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: 12px;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.15);
}
```

| Propriedade | O que faz |
| --- | --- |
| `background: rgba(...)` | Cor com transparência. O último número vai de 0 (invisível) a 1 (sólido) |
| `backdrop-filter: blur()` | Borra o que está atrás do cartão, sem borrar o texto dele |
| `-webkit-backdrop-filter` | Versão para Safari (iPhone e Mac) |
| `border` | Borda clara fina que deixa o vidro mais realista |
| `box-shadow` | Sombra suave |

Intensidade do desfoque:

| Valor | Efeito |
| --- | --- |
| `blur(2px)` | Leve |
| `blur(8px)` | Médio |
| `blur(20px)` | Forte |

### 5.4 Interações

- `.btn:hover` muda a cor do botão quando o mouse passa por cima.
- `input:focus-visible` mostra um contorno ao navegar pelo teclado. Isso ajuda a acessibilidade.
- `transition: background .2s` suaviza a troca de cor.

## 6. JavaScript

```javascript
const form = document.getElementById("formLogin");

form.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const usuario = form.usuario.value.trim();
  const senha = form.senha.value;
  console.log("Tentativa de login:", usuario);
});
```

- `addEventListener("submit", ...)` escuta o clique em Entrar.
- `preventDefault()` impede que a página recarregue.
- `.trim()` remove espaços no início e no fim do texto.
- Hoje o código só exibe um alerta de teste. Para um login real, envie os dados a um servidor com `fetch()`.

## 7. Personalização rápida

| Quero... | Altere |
| --- | --- |
| Mais desfoque | `blur(8px)` para `blur(15px)` |
| Cartão mais transparente | O último valor do `rgba` (ex.: `0.55` para `0.3`) |
| Outra cor do vidro | Os três primeiros valores do `rgba` |
| Cartão no centro | `justify-content: center` no `body` |
| Outra imagem | O nome do arquivo em `url("...")` |

## 8. Problemas comuns

- **O desfoque não aparece.** Confira se o fundo do cartão usa `rgba` e se existe uma imagem atrás dele.
- **Tudo ficou borrado, inclusive o texto.** Você usou `filter` em vez de `backdrop-filter`.
- **A imagem não carrega.** Verifique se `raposa.jpg` está na mesma pasta e se o nome está idêntico, incluindo maiúsculas e minúsculas.
- **O texto está difícil de ler.** Aumente a opacidade do fundo do cartão ou escureça a cor do texto.

## 9. Segurança (antes de publicar)

- Nunca valide a senha apenas no JavaScript do navegador. A verificação deve ser feita no servidor.
- Use HTTPS no site em produção.
- Nunca guarde senhas em texto puro no banco de dados. Use hash (por exemplo, bcrypt).

## 10. Próximos passos

- Conectar o formulário a um servidor (Node.js ou PHP).
- Criar a página de cadastro.
- Implementar a recuperação de senha.
- Trocar o botão do VK por Google ou outro provedor de login social.

# GPU na nuvem

Este guia é para o agente de IA (Claude, Codex ou outro) que vai levar uma coorte da The Forge até uma GPU alugada, treinar e trazer os pesos de volta. Serve também para a pessoa que acompanha.

> O agente prepara, confere e executa. Quem aprova o gasto, escolhe o provedor e faz o login é a pessoa. Nenhum passo deste guia autoriza gastar além do teto que ela escreveu.

## Antes de alugar

1. **A coorte está fechada.** A pasta do pacote (`GPU_<projeto>_v<N>`) tem os NPZ, o `manifesto.json`, o `treinar.py` e o `SHA256SUMS.txt`. Rode `python conferir_coorte.py <pasta>` e guarde a saída. Coorte que não passa na conferência não sobe.
2. **A licença permite o uso.** Leia o campo de procedência do manifesto. Rótulo derivado de modelo não comercial só treina modelo não comercial. O `treinar.py` recusa dado real sem `--licenca-confirmada`, e essa opção só entra depois que a pessoa confirmou a licença por escrito.
3. **Nada identificável sobe.** Acervo público, como TotalSegmentator ou COVID-19-20, pode subir nos termos da licença dele. TC do serviço só sobe com autorização da clínica, que é a controladora do dado. Na dúvida, não suba.
4. **O teto está escrito.** Peça à pessoa um teto em dólares e um tempo máximo. Anote os dois no recibo antes de começar.
5. **A credencial fica com a pessoa.** O login no provedor é feito por ela, na conta dela. Não grave chave de API em arquivo, em script ou em linha de comando que fique em histórico ou log. Não peça a chave no chat.

## Escolher a GPU

| coorte | memória | sugestão |
|---|---|---|
| grade 128×128×64, lote 1 | cerca de 8 GB | qualquer GPU de 16 GB ou mais |
| validação cruzada de 5 dobras | a mesma, cinco vezes o tempo | uma GPU de 40 a 80 GB, as dobras em sequência |
| teste de caminho (piloto) | mínima | a GPU mais barata disponível, uma época |

Consulte o preço por hora na página do provedor no momento do aluguel: ele muda. Some o armazenamento do volume, que é cobrado mesmo com a máquina parada.

## Subir e treinar

1. A pessoa cria a máquina (pod, instância) com uma imagem que tenha PyTorch e CUDA, e um volume persistente.
2. Envie o pacote para o volume (`rsync`, `scp` ou o utilitário de envio do provedor) e confira os hashes do outro lado:

```
sha256sum -c SHA256SUMS.txt
```

3. Faça uma rodada curta antes da longa:

```
python treinar.py --dados ./da --saida ./saida_teste --dobra 0 --epocas 1 --exigir-gpu --licenca-confirmada
```

4. Rode a longa em segundo plano, com log e ponto de controle no volume:

```
nohup python treinar.py --dados ./da --saida ./saida --dobra final --epocas 100 --misto --exigir-gpu --licenca-confirmada > treino.log 2>&1 &
```

5. Acompanhe pelo log. Se o gasto projetado passar do teto, pare e avise a pessoa antes de continuar.

## Trazer de volta e desligar

1. Baixe a pasta de saída e o log. Confira os hashes dos pesos depois da cópia.
2. **Pare e encerre a máquina.** Máquina parada com volume ainda cobra o volume. Apague o volume quando os pesos estiverem conferidos no computador da pessoa.
3. Grave o recibo junto dos pesos: provedor, GPU, horas, custo, teto, hashes do pacote e dos pesos, versão do `treinar.py` e a licença do conjunto.

## O que o modelo é

Os pesos treinados são rascunho de pesquisa. O contorno que eles produzem é rascunho de IA sujeito a revisão médica, e não serve para decisão clínica sem validação no serviço que o usa.

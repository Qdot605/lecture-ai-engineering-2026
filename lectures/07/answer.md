# 第7回 解答

## 演習

<!-- アカウント ID・メールアドレス・トークン・パスワード・画面の URL は書かないでください。`aws sts get-caller-identity` の `Arn` にはメールアドレスが含まれるので貼りません。plan は、problem.md の STEP 3 の手順 5 のコマンド（`terraform show -no-color day7.tfplan | sed ...`）の結果から貼ります。終わらなかった STEP は、空欄のままでかまいません。 -->

- STEP 3 の plan の最後の行：

     ```text
     Plan: 36 to add, 0 to change, 0 to destroy.
     ```

- STEP 3 の plan のうち、`aws_lambda_function.chat` のブロック（`# aws_lambda_function.chat will be created` の行から、対応する `}` まで）：

     ```text
     # aws_lambda_function.chat will be created
     + resource "aws_lambda_function" "chat" {
          + architectures                  = (known after apply)
          + arn                            = (known after apply)
          + code_sha256                    = (known after apply)
          + filename                       = "./.build/chat_lambda.zip"
          + function_name                  = "simplechat-chat"
          + handler                        = "index.lambda_handler"
          + id                             = (known after apply)
          + invoke_arn                     = (known after apply)
          + last_modified                  = (known after apply)
          + memory_size                    = 128
          + package_type                   = "Zip"
          + publish                        = false
          + qualified_arn                  = (known after apply)
          + qualified_invoke_arn           = (known after apply)
          + region                         = "us-east-1"
          + reserved_concurrent_executions = -1
          + response_streaming_invoke_arn  = (known after apply)
          + role                           = (known after apply)
          + runtime                        = "python3.14"
          + signing_job_arn                = (known after apply)
          + signing_profile_version_arn    = (known after apply)
          + skip_destroy                   = false
          + source_code_hash               = "brxEawySDbKyPxuBaYHMWxOTTst568fAsfmeVyulcu0="
          + source_code_size               = (known after apply)
          + tags_all                       = {
               + "Environment" = "Dev"
               + "ManagedBy"   = "Terraform"
               + "Project"     = "simplechat"
          }
          + timeout                        = 30
          + version                        = (known after apply)

          + environment {
               + variables = {
               + "MODEL_ID"                = "us.amazon.nova-lite-v1:0"
               + "SHARED_BEDROCK_ROLE_ARN" = "arn:aws:iam::<ACCOUNT_ID>:role/simplechat-shared-bedrock"
               }
          }

          + ephemeral_storage (known after apply)

          + logging_config (known after apply)

          + tracing_config (known after apply)
     }
     ```

- STEP 4 の apply の最後の行：

     実行時の最終行は未保存。

     代替確認として、以下のコマンドを実行し、Terraformの管理対象リソース数を確認した。

     ```bash
     terraform state list | grep -v '^data\.' | wc -l
     ```

     実行結果：

     ```text
     36
     ```

     初回planの作成予定件数（36件）と、現在の管理対象リソース数（36件）が一致していることを確認した。

     また、`terraform output` による出力値の取得、STEP 5での未認証アクセスの拒否、LambdaおよびBedrockの正常動作を確認したことから、デプロイは正常に完了したと判断した。

     ただし、applyの最終行そのものは記録できていないため、上記を代替Evidenceとした。

- STEP 4 の `cloudfront_distribution_id`：

     ```text
     E19KD8EQIC6DPS
     ```

- STEP 5 のログイン前の API の結果（`curl` の 1 行目）：

     ```text
     HTTP/2 401
     ```

     認証情報を付与せずにAPIへPOSTリクエストを送信したところ、HTTP 401 Unauthorizedが返された。未認証の利用者によるチャットAPIへのアクセスが拒否されることを確認した。

- STEP 5 の Lambda のログ（STEP 5 の手順 7 のコマンドで表示された行）：

     ```text
     2026-12-05T16:23:56.253000+00:00 2026/12/05/[$LATEST]5ac84af6d99f46e29abb7dcea23baef3 Using model: us.amazon.nova-lite-v1:0
     2026-12-05T16:24:00.529000+00:00 2026/12/05/[$LATEST]5ac84af6d99f46e29abb7dcea23baef3 Bedrock response: {"output": {"message": {"content": [{"text": "AWS Lambda は、Amazon Web Services（AWS）が提供する「Serverless Computing」サービスです。このサービスは、開発者がコードを実行するための環境をプロビジョニング、起動、管理することなく、イベントによって実行されるコードの自動実行を可能にします。以下に、AWS Lambdaの主要な特徴と機能を紹介します。\n\n### 主要な特徴\n\n1. **サーバーレスコンピューティング**: Lambdaでは、サーバーを管理する必要がないため、開発者はコードに集中できます。AWSが自動的にサーバーをスケールアップまたはスケールダウンします。\n\n2. **イベント駆動型**: Lambda関数は、AWSの他のサービス（例：S3バケット、DynamoDBテーブル、API Gateway、SNSトピックなど）からのイベントによってトリガーされます。\n\n3. **自動スケーリング**: Lambdaは自動的にコードの需要に合わせてスケーリングし、同時に実行される関数の数を増減します。\n\n4. **料金体系**: Lambdaは、コンピューティング時間とリクエスト数に基づいて課金されます。基本的には無料で利用でき、使用するほどに料金が発生します。\n\n### 機能\n\n1. **マルチ言語サポート**: LambdaはPython、Node.js、Java、C#、Go、Ruby、PowerShellなどの複数のプログラミング言語をサポートしています。\n\n2. **拡張機能**: AWS Lambda では、関数の処理時間を延長したり、メモリサイズを調整したりすることができます。\n\n3. **セキュリティ**: IAMロールを使用してLambda関数のセキュリティを管理し、必要に応じてVPC内の関数を実行することができます。\n\n4. **デバッグとモニタリング**: AWS CloudWatchとX-Rayを使用して、Lambda関数のパフォーマンスを監視し、デバッグすることができます。\n\n### 使用例\n\n- **ファイル処理**: S3バケットにアップロードされたファイルの処理\n- **リアルタイムデータ処理**: Kinesisストリームからのデータ処理\n- **ウェブアプリケーション**: API Gatewayを通じたAPIの作成\n\nAWS Lambdaは、サーバー管理の複雑さを軽減し、開発者の生産性を向上させるために設計されています。また、イベント駆動型のアーキテクチャにより、柔軟性と拡張性が高く、多くのアプリケーションやサービスに適しています。"}], "role": "assistant"}}, "stopReason": "end_turn", "usage": {"inputTokens": 6, "outputTokens": 506, "totalTokens": 512, "cacheReadInputTokenCount": 0, "cacheWriteInputTokenCount": 0}}
     2026-12-05T16:24:00.534000+00:00 2026/12/05/[$LATEST]5ac84af6d99f46e29abb7dcea23baef3 REPORT RequestId: 64a5ac84-c010-41e8-9508-b586b7c1b44d    Duration: 4339.31 ms    Billed Duration: 4340 ms Memory Size: 128 MB     Max Memory Used: 91 MB
     ```

     ログから確認した結果は以下のとおりである。

     | 評価項目 | 実測結果 |
     |---|---|
     | 使用モデル | us.amazon.nova-lite-v1:0 |
     | 入力トークン数 | 6 |
     | 出力トークン数 | 506 |
     | 合計トークン数 | 512 |
     | 回答の停止理由 | end_turn |
     | Lambda実行時間 | 4339.31 ms |
     | 課金対象実行時間 | 4340 ms |
     | 割り当てメモリ | 128 MB |
     | 最大使用メモリ | 91 MB |

- 気づき・疑問：

     今回の演習を通じて、TerraformによるIaCは、単にインフラ構築を自動化するだけでなく、構築前に変更対象や権限を確認し、意図しない変更を防ぐための仕組みとしても有効であると感じた。特に、planとapplyを分離し、確認した計画を適用するという考え方は、安全なリリース管理において重要であると考える。

     また、CognitoとAPI Gatewayによる認証制御、Lambdaによるアプリケーション処理、Bedrockによる回答生成、CloudWatch Logsによる監視など、役割ごとにサービスを分離することでAIアプリケーションが構成されていることを理解した。

     CloudWatch Logsからは、使用モデル、入出力トークン数、実行時間、メモリ使用量などを取得できた。これらは単なる動作確認にとどまらず、性能評価、コスト試算、モデル変更前後の比較にも活用できると考えた。

     一方で、AIシステムにおいては、インフラが正常に動作し、エラーなく回答が返ることと、生成された回答が要求品質を満たしていることは異なる。今回の演習では正常な回答生成を確認できたが、回答品質や性能の安定性を保証するには、別途評価基準と十分な試行回数が必要である。

     今後の宿題では、構成変更の妥当性、システムの動作、LLMの回答品質を分けて評価し、それぞれのEvidenceに基づいて安全なリリース判断を行う方法を検討したい。


## 宿題

<!-- 基礎・実装・発展1・発展2の順に進め、できたところまで書いて提出します。 -->

- どこまで進んだか：基礎 / 実装 / 発展1 / 発展2
- やったこと：
- 基礎の記録（動作・公開範囲・構成・月額試算。実装・発展1・発展2 は下の欄に書きます）：
- AI ツールを使った箇所と、自分で確かめた範囲：
- 気づき・疑問：

### 実装 の記録

<!-- 実装まで進んだら書きます。 -->

- 変更したところと理由：
- plan の差分（最後の行と、変わるリソース）：
- 変更の前後の結果（同じ質問での違い）：
- 戻し方と、戻した結果：

### 発展1 の記録

<!-- 発展1 まで進んだら書きます。API キーは書きません。 -->

- 接続先と、使ったモデル：
- API の仕様（認証・リクエストとレスポンスの形）：
- API キーの渡し方：
- 観測した失敗と、その原因・修正の根拠：
- 動作の結果（Lambda のログなど）：
- 元に戻した結果（発展2 に進む場合。plan の最後の行と、ログの `Using model:`）：

### 発展2 の記録

<!-- 発展2 まで進んだら書きます。plan やログは、必要な部分を貼り付けてかまいません（アカウント ID・メールアドレスは伏せます。plan は STEP 3 の手順 5 のコマンドの結果から貼ります）。 -->

- 2-1 判断の基準（Green を出す前に決めたもの）：
- 2-1 Green の変更：
- 2-1 各段階の plan の最後の行（エイリアス化・カナリア・切り替え・切り戻し）：
- 2-1 カナリアの結果（バージョンごとの回数、ログで見た違い）：
- 2-1 切り替えたか、切り戻したか、その理由：
- 2-1 切り戻しにかかった時間：
- 2-1 Terraform を通さずに切り戻したときの plan と、どちらにそろえたか：
- 2-2 使った AI と、指示（貼り付け）：
- 2-2 ① デプロイの報告と、自分の判断：
- 2-2 ② カナリアの状況の報告と、自分の判断：
- 2-2 ③ 切り替えの報告と、自分の判断：
- 2-2 AI の誤り・ルールに反した動き、自分で行った 2-1 との違い：

## 片付け

<!-- 宿題まで書き終え、もう AWS を使わないと決めたときに片付けて、この欄を書いて push します。
     期限を過ぎても発展を続ける場合は「後で行う」を選んで予定の時期を書き、片付けたらこの欄を書き直して push します。 -->

- 片付けの状況：済 / 後で行う（予定の時期：　　）
- `terraform destroy` の最後の行：
- state 用のバケットの削除（`delete-state-bucket.sh` の最後の行。バケット名に含まれるアカウント ID は伏せます）：

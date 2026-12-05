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

- どこまで進んだか：発展1 / 発展2
- やったこと：

     Terraformを用いたAWSへのチャットアプリケーションのデプロイに加え、Nova LiteからNova Microへのモデル変更を実施した。

     変更前後で同一の4問を各3回、合計24回評価し、正常動作率、処理時間、トークン使用量、推論費用、回答品質を比較した。

     モデル変更によって推論費用は約47.7%削減されたが、回答品質に明確な劣化が確認されたため、Nova Liteへ復元した。

- 基礎の記録（動作・公開範囲・構成・月額試算。実装・発展1・発展2 は下の欄に書きます）：

     #### ① 動作

     CloudWatch Logsから以下の実行結果を確認した。

     | 項目 | 実測結果 |
     |---|---|
     | 実行日時（JST） | 2026年12月6日 01:23:56 |
     | 使用モデル | us.amazon.nova-lite-v1:0 |
     | 入力トークン数 | 6 |
     | 出力トークン数 | 506 |
     | 合計トークン数 | 512 |
     | 停止理由 | end_turn |
     | Lambda実行時間 | 4339.31 ms |
     | 課金対象実行時間 | 4340 ms |
     | 割り当てメモリ | 128 MB |
     | 最大使用メモリ | 91 MB |

     Bedrockから回答が生成され、停止理由がend_turnであることから、推論処理が正常に終了したことを確認した。

     ただし、今回の結果は1回の実行結果であり、応答時間の安定性や回答品質を統計的に評価したものではない。

     #### ② 公開範囲

     CloudFrontのURLを知っていれば、ログイン画面にアクセスできる。一方、チャットAPIの利用にはCognitoによる認証が必要である。

     未認証の状態でAPIにPOSTリクエストを送信した結果、HTTP 401 Unauthorizedが返されることを確認した。

     また、Terraform planのCognitoの設定において、allow_admin_create_user_onlyがtrueであることを確認した。これにより、一般ユーザーによる自由なサインアップは許可されず、管理者によって登録された利用者に利用範囲が制限されている。

     #### ③ 構成

     terraform state listを実行し、構築したリソースと各AWSサービスの役割の対応関係を確認した。

     | AWSサービス | 代表的なTerraformリソース | 役割 |
     |---|---|---|
     | CloudFront | aws_cloudfront_distribution.website | フロントエンドの配信 |
     | S3 | aws_s3_bucket.website | フロントエンドファイルの保存 |
     | Cognito | aws_cognito_user_pool.chatbot | ユーザー認証 |
     | API Gateway | aws_api_gateway_rest_api.chatbot | APIリクエストの受付 |
     | API Gateway Authorizer | aws_api_gateway_authorizer.cognito | 認証情報の検証 |
     | Lambda | aws_lambda_function.chat | チャットリクエストの処理 |
     | IAM | aws_iam_role.chat_lambda | Lambdaの実行権限管理 |
     | IAM Policy | aws_iam_role_policy.chat_lambda_bedrock | Bedrockの呼び出し権限管理 |
     | Bedrock | Lambdaの環境変数MODEL_IDおよびIAM Policyで指定 | LLMによる回答生成 |
     | CloudWatch Logs | aws_cloudwatch_log_group.chat_lambda | 実行ログの記録 |

     Terraformの管理対象リソースは36件であり、初回planの作成予定件数と一致していることを確認した。

     また、Terraform stateを保存するS3バケットは、セットアップスクリプトによって別途作成されている。これにより、Codespaceを削除してもTerraformの管理情報を保持できる構成となっている。

     #### ④ 月額試算

     以下の利用条件を仮定した。

     | 項目 | 設定値 |
     |---|---|
     | 利用者数 | 100人 |
     | 1人あたりの質問数 | 10回／日 |
     | 月間稼働日数 | 20日 |
     | 月間質問数 | 20,000回 |
     | 1回あたりの入力トークン数 | 6 tokens |
     | 1回あたりの出力トークン数 | 506 tokens |
     | 入力単価 | 0.00006 USD／1,000 tokens |
     | 出力単価 | 0.00024 USD／1,000 tokens |

     料金参照先：https://aws.amazon.com/bedrock/pricing/

     月間質問数：

     100 × 10 × 20 = 20,000回

     入力トークン費用：

     20,000 × 6 ÷ 1,000 × 0.00006 = 0.0072 USD

     出力トークン費用：

     20,000 × 506 ÷ 1,000 × 0.00024 = 2.4288 USD

     月額推論費用：

     0.0072 + 2.4288 = 2.436 USD

     1 USD = 150円と仮定すると、月額約365円となる。

     今回は無料利用枠を差し引く前のBedrockの推論費用のみを試算した。Lambda、API Gateway、CloudFront、S3、Cognito、CloudWatch Logsなどの費用は含まれていない。

     また、1回の実測結果を全質問に適用した試算であるため、質問内容、回答の長さ、会話履歴などに応じて実際の費用は変動する。

- AI ツールを使った箇所と、自分で確かめた範囲：

     Quri、Copilot、ChatGPTを利用して、評価条件と評価基準の設計、Pythonによる評価・集計スクリプトの作成、Terraformの操作手順の整理、実験結果の分析、回答品質のレビューおよび解答の添削と文章化を行った。

     Terraformの設定変更、planとapplyの実行、Lambdaの呼び出し、CloudWatch Logsの取得、不足ログの再取得、評価スクリプトの実行、Baselineへの復元および構成差分の確認は自分で実施した。

- 気づき・疑問：

     AIシステムのリリース判断において、インフラの正常性とLLMの回答品質は別々に評価する必要があることを実感した。

     今回、変更前後ともに正常動作率は100%であったが、Nova Microでは専門的な技術概念や一般的な物語の説明に重大な誤りが観測された。また、両モデルで出力トークン数の上限に達し、回答が途中で終了する事象も確認した。

     この結果から、HTTPステータス、エラー率、応答時間などのシステム指標だけでは、AIシステムの品質劣化を十分に検出できないと考えた。

     さらに、CloudWatch Logsの取得時に一部のEvidenceが不足する事象が発生したため、ログ件数が試行回数と一致しない場合に集計を停止する仕組みを追加した。

     発展課題では、これらの知見を活用し、システムの正常性と回答品質を分離したリリース判定基準や、安全な切り戻しの仕組みを検討したい。

### 実装 の記録

<!-- 実装まで進んだら書きます。 -->

- 変更したところと理由：

     `simplechat/terraform/terraform.tfvars` の `model_id` を変更した。

     変更前：

     ```hcl
     model_id = "us.amazon.nova-lite-v1:0"
     ```

     変更後：

     ```hcl
     model_id = "us.amazon.nova-micro-v1:0"
     ```

     Nova Microへの変更によって、回答品質を大きく損なうことなく、推論費用と処理時間を削減できるかを確認することを目的とした。

     モデル変更による影響を評価するため、その他のインフラ構成、Lambdaのコード、メモリサイズ、生成設定などは変更しなかった。

- plan の差分（最後の行と、変わるリソース）：

     ```text
     # aws_lambda_function.chat will be updated in-place
     ~ resource "aws_lambda_function" "chat" {
          id                             = "simplechat-chat"
          tags                           = {}
          # (32 unchanged attributes hidden)

          ~ environment {
               ~ variables = {
               ~ "MODEL_ID"                = "us.amazon.nova-lite-v1:0" -> "us.amazon.nova-micro-v1:0"
                    # (1 unchanged element hidden)
               }
          }

          # (3 unchanged blocks hidden)
     }

     Plan: 0 to add, 1 to change, 0 to destroy.

     Changes to Outputs:
     ~ model_id = "us.amazon.nova-lite-v1:0" -> "us.amazon.nova-micro-v1:0"
     ```

     変更対象はLambdaの環境変数のみであり、リソースの削除、置き換え、IAM権限の変更がないことを確認してからapplyを実行した。

     applyの結果：

     ```text
     Apply complete! Resources: 0 added, 1 changed, 0 destroyed.
     ```

     初回デプロイではapplyの最終行を保存できなかったため、今回はteeコマンドを使用し、実行結果を保存した。

- 変更の前後の結果（同じ質問での違い）：

     #### ① 評価方法

     単純な動作確認だけでなく、モデル変更に伴う性能・費用・回答品質の変化を確認するため、PythonとAWS CLIを使用した評価スクリプトを作成した。

     以下の4問について、それぞれ3回ずつLambdaを直接呼び出した。会話履歴は毎回初期化し、変更前後で同一の条件を使用した。

     | ID | 評価質問 | 評価観点 |
     |---|---|---|
     | Q01 | Hello | 基本応答 |
     | Q02 | AWS Lambdaとは何ですか？3文で説明してください。 | 技術的正確性・指示追従性 |
     | Q03 | Open Loop検証とClosed Loop検証の違いを説明してください。 | 専門的な概念理解 |
     | Q04 | 桃太郎の話を3行で教えてください。 | 内容の正確性・指示追従性 |

     各モデル12回、合計24回の試行を実施した。

     Lambdaの直接呼び出しによる単体評価であるため、CognitoやAPI Gateway、ブラウザを含むEnd-to-End評価とは区別した。

     #### ② 定量評価結果

     | 評価項目 | Nova Lite | Nova Micro | 変化 |
     |---|---:|---:|---:|
     | 試行数 | 12 | 12 | — |
     | 正常動作件数 | 12 | 12 | — |
     | 正常動作率 | 100% | 100% | 維持 |
     | 平均クライアント処理時間 | 2.3664秒 | 2.3434秒 | 0.97%短縮 |
     | 平均Lambda実行時間 | 1339.60 ms | 1266.57 ms | 5.45%短縮 |
     | Warm時の平均Lambda実行時間 | 1339.60 ms | 1138.07 ms | 15.04%短縮 |
     | コールドスタート件数 | 0 | 1 | — |
     | 合計入力トークン数 | 123 | 123 | 変化なし |
     | 合計出力トークン数 | 2355 | 2108 | 10.49%削減 |
     | 出力上限到達件数 | 3 | 3 | 変化なし |
     | 推論費用（12回、USD） | 0.00057258 | 0.00029942 | 47.71%削減 |
     | 月額推論費用（20,000回、USD） | 0.9543 | 0.4990 | 約47.7%削減 |

     推論費用は以下の単価と実測トークン数から算出した。

     | モデル | 入力単価（USD/1,000 tokens） | 出力単価（USD/1,000 tokens） |
     |---|---:|---:|
     | Nova Lite | 0.00006 | 0.00024 |
     | Nova Micro | 0.000035 | 0.00014 |

     料金参照先：https://aws.amazon.com/bedrock/pricing/

     今回の試算はBedrockの推論費用のみを対象としている。

     また、CloudWatch Logsの初回取得時にはNova Microのログが12試行分そろっていなかったため、開始時刻と終了時刻を指定して再取得した。

     さらに、ログ件数と試行回数が一致しない場合には集計を停止する仕組みを集計スクリプトに追加した。これにより、不完全なEvidenceに基づいて性能や費用を評価することを防止した。

     #### ③ 回答品質の比較

     正常動作の判定とは別に、回答の関連性、正確性、完全性、指示追従性の観点から、生成された回答を確認した。

     | 評価ID | Nova Lite | Nova Micro |
     |---|---|---|
     | Q01 | 自然な応答。ただし一部冗長 | 自然かつ比較的簡潔な応答 |
     | Q02 | 概ね正確。3文の指示を遵守 | 概ね正確。3文の指示を遵守。ただし一部過度な一般化あり |
     | Q03 | フィードバックの有無という本質を概ね説明。ただし一部不正確 | 期待値の定義方法やテスト結果の再利用性を違いとして説明しており、本質的な誤りがある |
     | Q04 | 一般的な桃太郎の物語を概ね説明 | 桃の中から犬・猿・キジが現れる、カバが登場するなど、一般的な物語から大きく逸脱した回答を生成 |

     また、Q03では両モデルとも3試行すべてでstopReasonがmax_tokensとなり、出力上限の512トークンに達した。回答が途中で終了している例も確認した。

     Q04では、3行という指定を改行数で厳密に評価すると、両モデルとも指示を満たしていなかった。

     #### ④ 考察

     Nova Microへの変更により、今回の実験条件では推論費用を約47.7%削減でき、コールドスタートを除いたLambdaの平均実行時間も約15.0%短縮された。

     一方、回答品質については、専門的な技術概念の説明や一般的な物語の要約において、Nova Microで重大な誤りが観測された。

     特に、両モデルとも正常動作率は100%であったにもかかわらず、回答内容には明確な品質差が存在した。このことから、HTTPステータスやエラー率、応答時間のみを評価指標とした場合、回答品質の劣化を検出できないことが分かった。

     今回のモデル変更はインフラ構成変更の実装としては成功したが、実際のサービスへのリリース判断を想定すると、回答品質の劣化を理由にNova Microへの切り替えは見送るべきであると判断した。

     ただし、評価セットは4問、各モデル12試行と限定的であり、今回の結果をモデル全体の性能差として一般化することはできない。また、回答品質の評価は定性的なレビューであり、独立した評価者による判定の再現性は検証していない。

     発展課題では、システムの正常性、性能、コスト、回答品質を分離し、重要な品質要求を満たさない場合にはリリースを停止するHard Gateを設けたい。

- 戻し方と、戻した結果：

     `terraform.tfvars` の `model_id` を `us.amazon.nova-micro-v1:0` から `us.amazon.nova-lite-v1:0` に戻した。

     変更前に保存した設定ファイルと、復元後の設定ファイルをcmpコマンドで比較した結果、完全に一致していることを確認した。

     ```text
     PASS: Configuration matches baseline
     ```

     復元時のplanの差分：

     ```text
     # aws_lambda_function.chat will be updated in-place

     ~ "MODEL_ID" = "us.amazon.nova-micro-v1:0" -> "us.amazon.nova-lite-v1:0"

     Plan: 0 to add, 1 to change, 0 to destroy.
     ```

     復元時のapplyの結果：

     ```text
     Apply complete! Resources: 0 added, 1 changed, 0 destroyed.
     ```

     Lambdaリソースの更新は7秒で完了した。

     復元後にLambdaを直接呼び出し、正常に回答が生成されることを確認した。

     | 評価項目 | 結果 |
     |---|---|
     | Terraform Output | us.amazon.nova-lite-v1:0 |
     | Lambda Invoke StatusCode | 200 |
     | アプリケーションstatusCode | 200 |
     | success | true |
     | 入力トークン数 | 1 |
     | 出力トークン数 | 52 |
     | stopReason | end_turn |
     | Lambda Duration | 2680.47 ms |
     | Init Duration | 351.55 ms |

     CloudWatch Logsにおいても、実際にNova Liteが使用されていることを確認した。

     ```text
     Using model: us.amazon.nova-lite-v1:0
     ```

     最後に、terraform plan -detailed-exitcodeを実行し、実際のインフラ構成とTerraformの定義に差分がないことを確認した。

     ```text
     No changes. Your infrastructure matches the configuration.
     Exit code: 0
     ```

     以上より、設定ファイルの一致、Terraform管理下のインフラ構成の一致、および実行時の正常動作という3つの観点から、Baselineへの復元が完了したと判断した。

     なお、今回の復元方法はTerraformによる設定の再適用であり、Lambdaのバージョンやエイリアスを利用した切り戻しではない。発展2では、バージョンとエイリアスを利用したリリース管理を実践し、今回の復元方法との違いを確認する。

### 発展1 の記録

- 接続先と、使ったモデル：

     接続先：Google Gemini API

     使用モデル：gemini-3.5-flash-lite

     APIエンドポイント：

     ```text
     https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent
     ```

     既存のAmazon Bedrockを利用する実装を維持しながら、MODEL_IDに応じてBedrockとGemini APIを切り替える構成を実装した。

     Lambdaのパッケージング構成を変更しないため、外部ライブラリを追加せず、Python標準ライブラリのurllib.requestを使用した。

- API の仕様（認証・リクエストとレスポンスの形）：

     Gemini APIでは、HTTPSリクエストのx-goog-api-keyヘッダーによって認証を行う。

     BedrockとGemini APIの主なインターフェースの違いを以下に示す。

     | 項目 | Bedrock | Gemini API |
     |---|---|---|
     | 認証 | AWS IAM | APIキー |
     | 会話履歴 | messages | contents |
     | ユーザーのrole | user | user |
     | AIのrole | assistant | model |
     | メッセージ本文 | content[].text | parts[].text |
     | 生成設定 | inferenceConfig | generationConfig |
     | 最大出力トークン数 | maxTokens | maxOutputTokens |
     | 回答取得 | output.message.content | candidates[].content.parts |
     | トークン使用量 | usage | usageMetadata |
     | 停止理由 | stopReason | finishReason |

     Gemini APIのリクエスト例：

     ```json
     {
     "contents": [
     {
          "role": "user",
          "parts": [
          {
               "text": "桃太郎の話を3行で教えてください。"
          }
          ]
     }
     ],
     "generationConfig": {
     "maxOutputTokens": 512,
     "temperature": 0.7,
     "topP": 0.9
     }
     }
     ```

     既存アプリケーションで使用しているassistantのroleをGemini APIのmodelに変換し、Gemini APIから取得した回答を既存のレスポンス形式に戻す処理を実装した。

     これにより、フロントエンド、API Gateway、Cognitoの変更を行わず、Lambda内部でLLMの接続先を変更できる構成とした。

- API キーの渡し方：

     APIキーはAWS Secrets Managerに登録した。

     Secret名はsimplechat/gemini-api-keyとし、TerraformではSecretの値そのものではなく、データソースを使用してSecretのARNを参照した。

     Lambdaの環境変数GEMINI_SECRET_ARNにはSecretのARNのみを設定し、APIキーは実行時にSecrets Managerから取得する構成とした。

     また、Lambdaの実行ロールには、指定したSecretのARNに限定したsecretsmanager:GetSecretValue権限を付与した。

     IAMポリシーの概要を以下に示す。アカウントIDとSecret固有の識別子はマスキングしている。

     ```json
     {
     "Statement": [
     {
          "Action": "secretsmanager:GetSecretValue",
          "Effect": "Allow",
          "Resource": "arn:aws:secretsmanager:us-east-1:<ACCOUNT_ID>:secret:simplechat/gemini-api-key-<SUFFIX>"
     }
     ],
     "Version": "2012-10-17"
     }
     ```

     APIキーはソースコードやterraform.tfvarsに直接記載せず、Terraformのplanやstateにも値そのものを取り込まない設計とした。

     取得したAPIキーはLambdaの実行環境内でキャッシュし、同一実行環境におけるSecrets Managerへの繰り返しアクセスを抑制する構成とした。

- 観測した失敗と、その原因・修正の根拠：

     #### ① StudentロールによるSecret取得の失敗

     SecretへのAPIキー登録後、登録内容の一致を確認するため、StudentロールでGetSecretValueを実行したところ、AccessDeniedExceptionが発生した。

     エラーメッセージから、Studentロールにはsecretsmanager:GetSecretValueを許可するIAMポリシーが付与されていないことを確認した。

     このため、Studentロールの権限を変更するのではなく、Secretの存在確認にはDescribeSecretを使用し、APIキーの取得はLambda実行ロールに担当させる方針とした。

     Lambda実行ロールに対象Secretのみを取得できるIAMポリシーを追加した結果、LambdaからSecrets ManagerへのアクセスとGemini APIの認証に成功した。

     これにより、操作主体によって異なるIAM権限を設定することの重要性と、最小権限の原則を理解した。

     #### ② Terraformの設定値とシェルコマンドの混同

     Terraformの設定値を誤ってBashコマンドとして実行し、command not foundが発生した。

     設定ファイルの記述とシェルコマンドを混同したことが原因であり、terraform.tfvarsの設定値を確認した後、terraform validateによって構文と内部整合性を確認した。

     - 動作の結果（Lambda のログなど）：

     #### ① Gemini APIの単体確認

     AWS側を変更する前に、curlを使用してGemini APIを直接呼び出した。

     | 評価項目 | 結果 |
     |---|---|
     | HTTP Status | 200 |
     | modelVersion | gemini-3.5-flash-lite |
     | finishReason | STOP |
     | 入力トークン数 | 9 |
     | 出力トークン数 | 75 |
     | 合計トークン数 | 84 |

     「桃太郎の話を3行で教えて」という質問に対して、一般的な物語の内容に沿った回答が3行で生成されることを確認した。

     AWSの構成変更前に外部APIを単体で確認することで、問題が発生した場合に、外部API側とAWS側のどちらに原因があるのかを切り分けられるようにした。

     #### ② Terraformによる構成変更

     変更対象ファイル：

     - simplechat/lambda/index.py
     - simplechat/terraform/lambda.tf
     - simplechat/terraform/variables.tf
     - simplechat/terraform/terraform.tfvars（Git管理対象外）

     Pythonの構文検証、git diff --check、terraform fmt -check、terraform validateが成功することを確認した。

     planの結果：

     ```text
     Plan: 1 to add, 1 to change, 0 to destroy.
     ```

     新規作成されたリソース：

     ```text
     aws_iam_role_policy.chat_lambda_gemini
     ```

     更新されたリソース：

     ```text
     aws_lambda_function.chat
     ```

     Lambda実行ロールへのSecret取得権限の追加と、Lambdaのコードおよび環境変数の更新のみが行われることを確認した。

     applyの結果：

     ```text
     Apply complete! Resources: 1 added, 1 changed, 0 destroyed.
     Apply exit code: 0
     ```

     #### ③ LambdaからGemini APIへの接続確認

     Lambdaを直接呼び出した結果、以下の応答を確認した。

     ```text
     Application status: 200
     Success: True
     ```

     質問：

     桃太郎の話を3行で教えてください。

     回答：

     おばあさんが川から拾った桃から生まれた桃太郎が、犬・猿・キジを仲間にして鬼ヶ島へ向かいます。
     道中で仲間たちと協力し、見事に悪い鬼たちを退治しました。
     最後は宝物を持ち帰り、おじいさんやおばあさんと一緒に末永く幸せに暮らしました。

     CloudWatch Logsから以下のログを確認した（必要な部分を抜粋）。

     ```text
     Using model: gemini-3.5-flash-lite

     Gemini API key loaded from Secrets Manager

     Calling Gemini generateContent API

     Gemini response metadata: {"modelVersion": "gemini-3.5-flash-lite", "finishReason": "STOP", "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 78, "totalTokenCount": 89, "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 11}], "serviceTier": "standard"}}
     ```

     実測値：

     | 評価項目 | 結果 |
     |---|---:|
     | Lambda Duration | 3840.26 ms |
     | Init Duration | 372.57 ms |
     | Billed Duration | 4213 ms |
     | 入力トークン数 | 11 |
     | 出力トークン数 | 78 |
     | 合計トークン数 | 89 |
     | 最大使用メモリ | 91 MB |

     #### ④ 会話履歴の検証

     1回目の質問：

     私の好きな果物はりんごです。

     2回目の質問：

     私の好きな果物は何ですか？

     2回目のリクエストには、1回目のレスポンスに含まれるconversationHistoryを設定した。

     回答：

     あなたの好きな果物は「りんご」です！
     先ほど教えていただきましたよ。

     検証結果：

     ```text
     PASS: Conversation context retained
     ```

     既存アプリケーションの会話履歴形式を維持したまま、Gemini APIへのrole変換と複数ターンの会話が正しく機能することを確認した。

     #### ⑤ 異常系の検証

     空文字のメッセージを送信した結果：

     ```text
     Lambda Invoke StatusCode: 200
     Application statusCode: 400
     success: false
     error: message must be a non-empty string
     ```

     既存の入力検証処理がGemini API対応後も正常に機能することを確認した。

     Lambdaの呼び出し自体の成功と、アプリケーションとしての正常・異常判定を分離して評価する必要があることを理解した。

     #### ⑥ ブラウザ経由のEnd-to-End検証

     ブラウザからCloudFront経由でチャットアプリケーションにアクセスし、Cognitoによる認証後に質問を送信した。

     CloudWatch Logsから、バックエンドでGemini APIが使用されていることを確認した。

     ```text
     Using model: gemini-3.5-flash-lite
     ```

     | 評価項目 | 実測結果 |
     |---|---|
     | modelVersion | gemini-3.5-flash-lite |
     | finishReason | STOP |
     | 入力トークン数 | 13 |
     | 出力トークン数 | 80 |
     | 合計トークン数 | 93 |
     | Lambda Duration | 946.06 ms |
     | Billed Duration | 947 ms |
     | 最大使用メモリ | 92 MB |

     フロントエンドや認証機構を変更することなく、バックエンドのLLMをBedrockからGeminiに切り替えられることを確認した。

     #### ⑦ 初回実行と後続実行の比較

     | 実行条件 | Lambda Duration |
     |---|---:|
     | 初回実行 | 3840.26 ms |
     | 会話履歴検証 Turn 1 | 1636.81 ms |
     | 会話履歴検証 Turn 2 | 813.39 ms |
     | ブラウザ経由 | 946.06 ms |
     | 不正入力 | 14.37 ms |

     後続の正常系3回の平均実行時間は1132.09 msであり、初回実行と比較して約70.5%短かった。

     また、初回実行時のCloudWatch Logsのタイムスタンプから、Secret取得関連処理とGemini API呼び出し関連処理の時間を概算した。

     | 処理 | 概算時間 |
     |---|---:|
     | Secret取得関連処理 | 2241 ms |
     | Gemini API呼び出し・応答解析 | 1577 ms |
     | その他 | 約22 ms |

     APIキーのキャッシュによってSecrets Managerへの繰り返しアクセスを省略できる設計としているが、質問内容や出力トークン数も異なるため、今回の実行時間の差をキャッシュ単独の効果として定量化することはできない。

     また、不正入力の場合は14.37 msで処理が終了した。LLMを呼び出す前に入力検証を行うことは、不必要な推論費用や処理時間の抑制にも有効であると考えた。

     #### ⑧ 考察

     今回の実装では、外部LLM APIとのインターフェースの違いをLambda内部で吸収することによって、フロントエンドや認証システムを変更せずに接続先を切り替えることができた。

     また、StudentロールによるSecretの読み出しは拒否される一方、対象Secretへのアクセス権限を付与したLambda実行ロールからは正常にAPIキーを取得できた。

     この結果から、APIキーを安全に管理するためには、秘密情報をソースコードから分離するだけでなく、アクセス主体とアクセス対象を限定することが重要であると理解した。

     さらに、実行ログからSecret取得関連処理も応答時間に影響することが分かった。実行環境内でのキャッシュは性能改善に有効と考えられる一方、APIキーのローテーションに対応するためには、キャッシュの有効期限や再取得条件の設計も必要になると考えた。

     なお、今回の検証は外部API接続、認証、インターフェース互換性の確認を目的としており、モデル間の性能や回答品質の統計的な比較は行っていない。

     また、GeminiのthoughtSignatureなど、既存のテキスト会話形式に含まれない情報は保持しない実装とした。今回の複数ターン検証では問題が発生しなかったが、より複雑なツール呼び出しや長い会話履歴への対応については追加検証が必要である。

- 元に戻した結果（発展2 に進む場合。plan の最後の行と、ログの `Using model:`）：

     発展2に進むため、Gemini API連携の実装差分をGitパッチとして保存した後、変更した3ファイルを発展1開始前のコミットから復元した。

     保存したパッチの変更規模：

     ```text
     3 files changed, 205 insertions(+), 42 deletions(-)
     ```

     terraform.tfvarsについてもmodel_idをNova Liteへ戻し、変更前に保存したファイルと完全に一致することをcmpコマンドで確認した。

     ```text
     PASS: Configuration matches original baseline
     ```

     復元時のplanの結果：

     ```text
     Plan: 0 to add, 1 to change, 1 to destroy.
     ```

     変更対象：

     ```text
     aws_lambda_function.chat
     ```

     削除対象：

     ```text
     aws_iam_role_policy.chat_lambda_gemini
     ```

     Lambdaのソースコードのハッシュ値が変更前の値に戻ること、MODEL_IDがNova Liteに戻ること、GEMINI_SECRET_ARNが削除されることを確認した。

     復元時のapplyの結果：

     ```text
     Apply complete! Resources: 0 added, 1 changed, 1 destroyed.
     Apply exit code: 0
     ```

     Lambdaの更新は14秒、Gemini用IAMポリシーの削除は1秒で完了した。

     復元後に「Hello」という質問でLambdaを直接呼び出し、正常に応答することを確認した。

     | 評価項目 | 実測結果 |
     |---|---|
     | Lambda Invoke StatusCode | 200 |
     | Application statusCode | 200 |
     | success | true |
     | 入力トークン数 | 1 |
     | 出力トークン数 | 31 |
     | 合計トークン数 | 32 |
     | stopReason | end_turn |
     | Lambda Duration | 2740.61 ms |
     | Init Duration | 359.42 ms |
     | Billed Duration | 3101 ms |
     | 最大使用メモリ | 90 MB |

     CloudWatch Logsにおいて、実際の使用モデルがNova Liteに戻っていることを確認した。

     ```text
     Using model: us.amazon.nova-lite-v1:0
     ```

     最後にterraform plan -detailed-exitcodeを実行し、Terraform管理下のインフラ構成と設定ファイルに差分がないことを確認した。

     ```text
     No changes. Your infrastructure matches the configuration.
     Exit code: 0
     ```

     以上より、ソースコード、設定ファイル、Terraform管理下のインフラ構成、および実行時の正常性の観点から、Baselineへの復元が完了したと判断した。

     なお、AWS CLIで作成したSecrets ManagerのSecretはTerraform管理外のリソースであるため、今回の復元では削除していない。全課題終了後の片付け時に別途削除する。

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

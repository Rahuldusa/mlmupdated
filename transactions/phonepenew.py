from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from subscription.models import SubscriptionPlanVariant
from users.models import User
from .utils import *  
from subscription.models import *
from transactions.models import *
from users.models import *
import os
from datetime import date
from django.utils import timezone
from io import BytesIO
from datetime import datetime
from django.core.files.base import ContentFile
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle
from reportlab.lib import colors
import os
from django.conf import settings





class SubscriptionInitiatePaymentAPIView(APIView):
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            variant_id = request.data.get("variant_id")
            redirect_url = request.data.get("redirect_url")

            if not all([user_id, variant_id, redirect_url]):
                return Response({"error": "Missing required fields"}, status=400)

            user = User.objects.get(user_id=user_id)
            variant = SubscriptionPlanVariant.objects.get(variant_id=variant_id)
            amount = int(variant.price * 100)  # PhonePe requires amount in paise

            result = initiate_payment(amount=amount, redirect_url=redirect_url)

            return Response({
                "merchant_order_id": result["merchant_order_id"],
                "payment_url": result["redirect_url"]
            }, status=status.HTTP_200_OK)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except SubscriptionPlanVariant.DoesNotExist:
            return Response({"error": "Subscription plan not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)






class PropertyInitiatePaymentAPIView(APIView):
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            property_id = request.data.get("property_id")
            payment_type = request.data.get("payment_type")
            redirect_url = request.data.get("redirect_url")

            if not all([user_id, property_id, payment_type, redirect_url]):
                return Response({"error": "Missing required fields"}, status=400)

            user = User.objects.get(user_id=user_id)
            property_obj = Property.objects.get(property_id=property_id)

            if payment_type == "Booking-Amount":
                amount = int(property_obj.booking_amount * 100)
            elif payment_type == "Full-Amount":
                amount = int(property_obj.property_value_without_booking_amount * 100)
            else:
                return Response({"error": "Invalid payment_type. Use 'Booking-Amount' or 'Full-Amount'"}, status=400)

            result = initiate_payment(amount=amount, redirect_url=redirect_url)

            return Response({
                "merchant_order_id": result["merchant_order_id"],
                "payment_url": result["redirect_url"]
            }, status=200)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except Property.DoesNotExist:
            return Response({"error": "Property not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)









class PropertyInitiatePaymentAPIView_new1(APIView):
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            property_id = request.data.get("property_id")
            payment_type = request.data.get("payment_type")
            redirect_url = request.data.get("redirect_url")

            if not all([user_id, property_id, payment_type]):
                return Response({"error": "Missing required fields"}, status=400)

            user = User.objects.get(user_id=user_id)
            property_obj = Property.objects.get(property_id=property_id)

            # ---------------------------
            # CASE 1: Booking-Amount → Online (PhonePe)
            # ---------------------------
            if payment_type == "Booking-Amount":
                if not redirect_url:
                    return Response({"error": "redirect_url is required for online payment"}, status=400)

                amount = int(property_obj.booking_amount * 100)
                result = initiate_payment(amount=amount, redirect_url=redirect_url)

                return Response({
                    "payment_type": "Booking-Amount",
                    "merchant_order_id": result["merchant_order_id"],
                    "payment_url": result["redirect_url"],
                    "message": "Redirect to PhonePe for booking payment"
                }, status=200)

            # ---------------------------
            # CASE 2: Full-Amount → Manual (Cash)
            # ---------------------------
            elif payment_type == "Full-Amount":
                # No PhonePe API call
                total_amount = float(property_obj.property_value_without_booking_amount)
                return Response({
                    "payment_type": "Full-Amount",
                    "payment_mode": "Manual (Cash)",
                    "total_amount": total_amount,
                    "message": f"Manual cash payment required of ₹{total_amount} for Full-Amount purchase."
                }, status=200)

            # ---------------------------
            # Invalid type
            # ---------------------------
            else:
                return Response({
                    "error": "Invalid payment_type. Use 'Booking-Amount' or 'Full-Amount'"
                }, status=400)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except Property.DoesNotExist:
            return Response({"error": "Property not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)





def generate_transaction_doc_number():
    # Get the highest numeric part from existing invoice numbers
    last_invoice = (
        Transaction.objects
        .filter(document_number__startswith='INV')
        .order_by('-transaction_id')      # or '-doc_number' if id isn’t guaranteed sequential
        .first()
    )

    if last_invoice and last_invoice.document_number:
        # Extract digits after 'INV' and convert to int
        try:
            last_number = int(last_invoice.document_number.replace('INV', ''))
        except ValueError:
            last_number = 0
    else:
        last_number = 0

    next_number = last_number + 1
    return f"INV{next_number}"


class SubscriptionConfirmPaymentAPIView(APIView):
    def post(self, request):
        try:
            merchant_order_id = request.data.get("merchant_order_id")
            user_id = request.data.get("user_id")
            variant_id = request.data.get("variant_id")

            if not all([merchant_order_id, user_id, variant_id]):
                return Response({"error": "Missing required fields"}, status=400)

            # Step 1: Check payment status from PhonePe
            payment_status_data = check_payment_status(merchant_order_id)
            payment_state = payment_status_data.get("status")

            if payment_state != "COMPLETED":
                return Response({
                    **payment_status_data,
                    "message": "Payment not completed"
                }, status=202)

            # Step 2: Get user and variant
            user = User.objects.get(user_id=user_id)
            variant = SubscriptionPlanVariant.objects.get(variant_id=variant_id)
            plan_name = variant.plan_id.plan_name
            price = variant.price
            

            # Step 3: Extract payment details
            payment_details = payment_status_data.get("payment_details", [])
            phone_pe_transaction_id = payment_details[0]["transaction_id"] if payment_details else None
            payment_mode_from_response = payment_details[0]["payment_mode"] if payment_details else None

            # Step 4: Generate document number for invoice
            #doc_type = "invoice"
            #doc_number = generate_transaction_doc_number(doc_type)
            doc_number = generate_transaction_doc_number()


            

            # Step 6: Create transaction with invoice details
            transaction = Transaction.objects.create(
                user_id=user,
                transaction_for='subscription',
                paid_amount=price,
                payment_mode=payment_mode_from_response,
                subscription_variant=variant,
                plan_name=plan_name,
                
                phone_pe_merchant_order_id=payment_status_data.get("merchant_order_id"),
                phone_pe_order_id=payment_status_data.get("order_id"),
                phone_pe_transaction_id=phone_pe_transaction_id,
                #document_type=doc_type,
                document_number=doc_number
            )

            # Step 5: Create subscription
            Subscription.objects.create(
                user_id=user,
                subscription_variant=variant,
                subscription_status='paid'
            )

            user.status = 'active'
            user.save()

            # Step 7: Generate invoice PDF for subscription
            #generate_subscription_invoice_pdf(transaction, user, variant, doc_number, doc_type)
            generate_subscription_invoice_pdf(transaction, user, variant, doc_number)


            return Response({
                "message": "Payment verified, subscription created, and invoice generated successfully",
                **payment_status_data
            }, status=201)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except SubscriptionPlanVariant.DoesNotExist:
            return Response({"error": "Subscription plan not found"}, status=404)
        except Exception as e:
            return Response({'error': str(e)}, status=500)






class PropertyConfirmPaymentAPIView(APIView):
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            property_id = request.data.get("property_id")
            payment_type = request.data.get("payment_type")  # 'Full-Amount' or 'Booking-Amount'
            merchant_order_id = request.data.get("merchant_order_id")
            doc_file = request.FILES.get("document_file")
            # 🔥 CRITICAL FIX: Check for duplicate transaction first
            existing_transaction = Transaction.objects.filter(
                phone_pe_merchant_order_id=merchant_order_id,
                payment_type=payment_type,
                property_id=property_id
            ).first()
            
            if existing_transaction:
                return Response({
                    "message": "Transaction already processed",
                    "transaction_id": existing_transaction.id,
                    "document_number": existing_transaction.document_number
                }, status=200)  # Return 200 instead of error

            if not all([user_id, property_id, payment_type, merchant_order_id]):
                return Response({"error": "Missing required fields"}, status=400)

            user = User.objects.get(user_id=user_id)
            property_obj = Property.objects.get(property_id=property_id)

            # Step 1: Check payment status
            payment_status_data = check_payment_status(merchant_order_id)
            payment_state = payment_status_data.get("status")

            if payment_state != "COMPLETED":
                return Response({
                    **payment_status_data,
                    "message": "Payment not completed"
                }, status=202)

            # Step 2: Extract payment details
            payment_details = payment_status_data.get("payment_details", [])
            phone_pe_transaction_id = payment_details[0]["transaction_id"] if payment_details else None
            payment_mode = payment_details[0]["payment_mode"] if payment_details else None

            # Step 3: Determine amounts and logic
            if payment_type == "Booking-Amount":
                new_status = "booked"
                paid_amount = property_obj.booking_amount
                remaining_amount = property_obj.property_value_without_booking_amount

                date_field = "booking_date"
                #doc_type = "receipt"
            elif payment_type == "Full-Amount":
                new_status = "purchased"
                paid_amount = property_obj.property_value_without_booking_amount
                remaining_amount = 0.00
                date_field = "purchase_date"
                #doc_type = "invoice"
            else:
                return Response({"error": "Invalid payment_type"}, status=400)

            # Step 4: Generate document number and optionally rename file
            doc_number = generate_transaction_doc_number()

            if doc_file:
                ext = os.path.splitext(doc_file.name)[1]
                doc_file.name = f"{doc_number}{ext}"

            # Step 5: Check for duplicate transactions
            if UserProperty.objects.filter(user=user, property=property_obj, status=new_status).exists():
                return Response({"error": f"Property already {new_status} by this user"}, status=400)

            if property_obj.status == "sold":
                return Response({"error": "Property already sold"}, status=400)
            
            # Extract user roles
            user_roles = user.roles.all().values_list("role_name", flat=True)
            role_str = user_roles[0] if user_roles else None


            # Step 6: Create Transaction
            transaction = Transaction.objects.create(
                user_id=user,
                
                property_id=property_obj,
                property_name = property_obj.property_title,
                property_value = property_obj.total_property_value,
                remaining_amount = remaining_amount,
                company_commission = property_obj.company_commission,
                transaction_for="property",
                role=role_str,
                paid_amount=paid_amount,
                payment_mode=payment_mode,
                phone_pe_merchant_order_id=payment_status_data.get("merchant_order_id"),
                phone_pe_order_id=payment_status_data.get("order_id"),
                phone_pe_transaction_id=phone_pe_transaction_id,
                payment_type=payment_type,
                #document_type=doc_type,
                document_number=doc_number,
                document_file=doc_file,
            )

            #generate_invoice_pdf(transaction, user, property_obj, doc_number)

            # inside PropertyConfirmPaymentAPIView after creating `transaction`
            generate_invoice_pdf(transaction, user, property_obj, doc_number, payment_type)


            # Step 7: Create or update UserProperty
            user_property, created = UserProperty.objects.get_or_create(
                user=user,
                property=property_obj,
                defaults={"status": new_status, date_field: timezone.now().date()}
            )

            if not created and new_status == "purchased" and user_property.status != "purchased":
                user_property.status = "purchased"
                setattr(user_property, date_field, timezone.now().date())
                user_property.save()

            # Step 8: Update Property status
            if new_status == "purchased" and property_obj.status == "booked":
                property_obj.status = "sold"
            elif new_status == "booked" and property_obj.status == "available":
                property_obj.status = "booked"
            property_obj.save()

            return Response({
                "message": "Payment verified and transaction recorded successfully",
                **payment_status_data
            }, status=201)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except Property.DoesNotExist:
            return Response({"error": "Property not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)











class PropertyConfirmPaymentAPIView_new1(APIView):
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            property_id = request.data.get("property_id")
            payment_type = request.data.get("payment_type")  # Booking-Amount | Full-Amount
            merchant_order_id = request.data.get("merchant_order_id")
            doc_file = request.FILES.get("document_file")

            # Manual cash fields
            cash_reference = request.data.get("cash_reference")
            cash_receipt = request.FILES.get("cash_receipt")

            if not all([user_id, property_id, payment_type]):
                return Response({"error": "Missing required fields"}, status=400)

            user = User.objects.get(user_id=user_id)
            property_obj = Property.objects.get(property_id=property_id)

            # User role
            user_roles = user.roles.all().values_list("role_name", flat=True)
            role_str = user_roles[0] if user_roles else None

            # ---------------------------------------------------------
            # CASE 1: Booking Amount (PhonePe Online Payment)
            # ---------------------------------------------------------
            if payment_type == "Booking-Amount":
                if not merchant_order_id:
                    return Response({"error": "Missing merchant_order_id"}, status=400)

                # Step 1: Verify payment status
                payment_status_data = check_payment_status(merchant_order_id)
                payment_state = payment_status_data.get("status")

                if payment_state != "COMPLETED":
                    return Response({
                        "status": payment_state,
                        "message": "Payment not completed"
                    }, status=202)

                # Payment details
                payment_details = payment_status_data.get("payment_details", [])
                phone_pe_transaction_id = payment_details[0]["transaction_id"] if payment_details else None
                payment_mode = payment_details[0]["payment_mode"] if payment_details else None

                # ---------------------------------------------------------
                # FIX: Prevent duplicate PhonePe callbacks (IDEMPOTENCY)
                # ---------------------------------------------------------
                existing_txn = Transaction.objects.filter(
                    phone_pe_merchant_order_id=payment_status_data.get("merchant_order_id")
                ).first()

                if existing_txn:
                    return Response({
                        "message": "Duplicate callback ignored",
                        "transaction_id": existing_txn.transaction_id
                    }, status=200)

                # Step 2: Amount calculation
                new_status = "booked"
                paid_amount = property_obj.booking_amount
                remaining_amount = property_obj.property_value_without_booking_amount
                date_field = "booking_date"

                # Step 3: Prevent duplicate bookings
                if UserProperty.objects.filter(user=user, property=property_obj, status=new_status).exists():
                    return Response({"error": "Property already booked by this user"}, status=400)

                if property_obj.status == "sold":
                    return Response({"error": "Property already sold"}, status=400)

                # Step 4: Generate document number
                doc_number = generate_transaction_doc_number()
                if doc_file:
                    ext = os.path.splitext(doc_file.name)[1]
                    doc_file.name = f"{doc_number}{ext}"

                # ---------------------------------------------------------
                # Step 5: CREATE TRANSACTION (Only ONE allowed)
                # ---------------------------------------------------------
                transaction = Transaction.objects.create(
                    user_id=user,
                    property_id=property_obj,
                    property_name=property_obj.property_title,
                    property_value=property_obj.total_property_value,
                    remaining_amount=remaining_amount,
                    company_commission=property_obj.company_commission,
                    transaction_for="property",
                    role=role_str,
                    paid_amount=paid_amount,
                    payment_mode=payment_mode,
                    phone_pe_merchant_order_id=payment_status_data.get("merchant_order_id"),
                    phone_pe_order_id=payment_status_data.get("order_id"),
                    phone_pe_transaction_id=phone_pe_transaction_id,
                    payment_type=payment_type,
                    document_number=doc_number,
                    document_file=doc_file,
                )

                # Step 6: Generate invoice PDF
                generate_invoice_pdf(transaction, user, property_obj, doc_number, payment_type)

                # Step 7: Update UserProperty & Property
                user_property, created = UserProperty.objects.get_or_create(
                    user=user,
                    property=property_obj,
                    defaults={"status": new_status, date_field: timezone.now().date()}
                )

                if not created:
                    user_property.status = new_status
                    setattr(user_property, date_field, timezone.now().date())
                    user_property.save()

                if property_obj.status == "available":
                    property_obj.status = "booked"
                    property_obj.owner = user
                    property_obj.save()

                return Response({"message": "Booking payment confirmed"}, status=201)

            # ---------------------------------------------------------
            # CASE 2: Full Amount (Manual Cash Payment)
            # ---------------------------------------------------------
            elif payment_type == "Full-Amount":

                paid_amount = float(property_obj.property_value_without_booking_amount)

                # Step 1: Generate document number
                doc_number = generate_transaction_doc_number()
                if cash_receipt:
                    ext = os.path.splitext(cash_receipt.name)[1]
                    cash_receipt.name = f"{doc_number}{ext}"

                # Step 2: Prevent duplicates
                if UserProperty.objects.filter(user=user, property=property_obj, status="purchased").exists():
                    return Response({"error": "Already Purchased"}, status=400)

                if property_obj.status == "sold":
                    return Response({"error": "Property already sold"}, status=400)

                # Step 3: Create transaction
                transaction = Transaction.objects.create(
                    user_id=user,
                    
                    property_id=property_obj,
                    property_name=property_obj.property_title,
                    property_value=property_obj.total_property_value,
                    remaining_amount=0,
                    company_commission=property_obj.company_commission,
                    transaction_for="property",
                    role=role_str,
                    paid_amount=paid_amount,
                    payment_mode="Cash",
                    payment_type="Full-Amount",
                    document_number=doc_number,
                    document_file=cash_receipt,
                )

                # Step 4: Generate invoice
                generate_invoice_pdf(transaction, user, property_obj, doc_number, payment_type)

                # Step 5: Update user-property
                user_property, _ = UserProperty.objects.get_or_create(
                    user=user,
                    property=property_obj,
                    defaults={"status": "purchased", "purchase_date": timezone.now().date()}
                )
                user_property.status = "purchased"
                user_property.purchase_date = timezone.now().date()
                user_property.save()

                # Step 6: Update property status
                property_obj.status = "sold"
                property_obj.owner = user
                property_obj.save()

                return Response({"message": "Full payment processed"}, status=201)

            else:
                return Response({"error": "Invalid payment_type"}, status=400)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except Property.DoesNotExist:
            return Response({"error": "Property not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)
        







class PropertyConfirmPaymentAPIViewdonotcreateduplicatetransactions(APIView):
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            property_id = request.data.get("property_id")
            payment_type = request.data.get("payment_type")  # Booking-Amount | Full-Amount
            merchant_order_id = request.data.get("merchant_order_id")
            doc_file = request.FILES.get("document_file")

            # Manual cash fields
            cash_reference = request.data.get("cash_reference")
            cash_receipt = request.FILES.get("cash_receipt")

            if not all([user_id, property_id, payment_type]):
                return Response({"error": "Missing required fields"}, status=400)

            user = User.objects.get(user_id=user_id)
            property_obj = Property.objects.get(property_id=property_id)

            # User role
            user_roles = user.roles.all().values_list("role_name", flat=True)
            role_str = user_roles[0] if user_roles else None

            # ---------------------------------------------------------
            # CASE 1: Booking Amount (PhonePe Online Payment)
            # ---------------------------------------------------------
            if payment_type == "Booking-Amount":
                if not merchant_order_id:
                    return Response({"error": "Missing merchant_order_id"}, status=400)

                # Step 1: Verify payment status
                payment_status_data = check_payment_status(merchant_order_id)
                payment_state = payment_status_data.get("status")

                if payment_state != "COMPLETED":
                    return Response({
                        "status": payment_state,
                        "message": "Payment not completed"
                    }, status=202)

                # Payment details
                payment_details = payment_status_data.get("payment_details", [])
                phone_pe_transaction_id = payment_details[0]["transaction_id"] if payment_details else None
                payment_mode = payment_details[0]["payment_mode"] if payment_details else None

                # ---------------------------------------------------------
                # FIX: Prevent duplicate PhonePe callbacks (IDEMPOTENCY)
                # ---------------------------------------------------------
                existing_txn = Transaction.objects.filter(
                    phone_pe_merchant_order_id=payment_status_data.get("merchant_order_id")
                ).first()

                if existing_txn:
                    return Response({
                        "message": "Duplicate callback ignored",
                        "transaction_id": existing_txn.transaction_id
                    }, status=200)

                # Step 2: Amount calculation
                new_status = "booked"
                paid_amount = property_obj.booking_amount
                remaining_amount = property_obj.property_value_without_booking_amount
                date_field = "booking_date"

                # Step 3: Prevent duplicate bookings
                if UserProperty.objects.filter(user=user, property=property_obj, status=new_status).exists():
                    return Response({"error": "Property already booked by this user"}, status=400)

                if property_obj.status == "purchased":
                    return Response({"error": "Property already purchased"}, status=400)

                # Step 4: Generate document number
                doc_number = generate_transaction_doc_number()
                if doc_file:
                    ext = os.path.splitext(doc_file.name)[1]
                    doc_file.name = f"{doc_number}{ext}"

                # ---------------------------------------------------------
                # Step 5: CREATE TRANSACTION (Only ONE allowed)
                # ---------------------------------------------------------
                transaction = Transaction.objects.create(
                    user_id=user,
                    property_id=property_obj,
                    property_name=property_obj.property_title,
                    property_value=property_obj.total_property_value,
                    remaining_amount=remaining_amount,
                    company_commission=property_obj.company_commission,
                    transaction_for="property",
                    role=role_str,
                    paid_amount=paid_amount,
                    payment_mode=payment_mode,
                    phone_pe_merchant_order_id=payment_status_data.get("merchant_order_id"),
                    phone_pe_order_id=payment_status_data.get("order_id"),
                    phone_pe_transaction_id=phone_pe_transaction_id,
                    payment_type=payment_type,
                    document_number=doc_number,
                    document_file=doc_file,
                )

                # Step 6: Generate invoice PDF
                generate_invoice_pdf(transaction, user, property_obj, doc_number, payment_type)

                # Step 7: Update UserProperty & Property
                user_property, created = UserProperty.objects.get_or_create(
                    user=user,
                    property=property_obj,
                    defaults={"status": new_status, date_field: timezone.now().date()}
                )

                if not created:
                    user_property.status = new_status
                    setattr(user_property, date_field, timezone.now().date())
                    user_property.save()

                if property_obj.status == "available":
                    property_obj.status = "booked"
                    property_obj.save()

                return Response({"message": "Booking payment confirmed"}, status=201)

            # ---------------------------------------------------------
            # CASE 2: Full Amount (Manual Cash Payment)
            # ---------------------------------------------------------
            elif payment_type == "Full-Amount":

                paid_amount = float(property_obj.property_value_without_booking_amount)

                # Step 1: Generate document number
                doc_number = generate_transaction_doc_number()
                if cash_receipt:
                    ext = os.path.splitext(cash_receipt.name)[1]
                    cash_receipt.name = f"{doc_number}{ext}"

                # Step 2: Prevent duplicates
                if UserProperty.objects.filter(user=user, property=property_obj, status="purchased").exists():
                    return Response({"error": "Already Purchased"}, status=400)

                if property_obj.status == "purchased":
                    return Response({"error": "Property already purchased"}, status=400)

                # Step 3: Create transaction
                transaction = Transaction.objects.create(
                    user_id=user,
                    username=user.username,
                    property_id=property_obj,
                    property_name=property_obj.property_title,
                    property_value=property_obj.total_property_value,
                    remaining_amount=0,
                    company_commission=property_obj.company_commission,
                    transaction_for="property",
                    role=role_str,
                    paid_amount=paid_amount,
                    payment_mode="Cash",
                    payment_type="Full-Amount",
                    document_number=doc_number,
                    document_file=cash_receipt,
                )

                # Step 4: Generate invoice
                generate_invoice_pdf(transaction, user, property_obj, doc_number, payment_type)

                # Step 5: Update user-property
                user_property, _ = UserProperty.objects.get_or_create(
                    user=user,
                    property=property_obj,
                    defaults={"status": "purchased", "purchase_date": timezone.now().date()}
                )
                user_property.status = "purchased"
                user_property.purchase_date = timezone.now().date()
                user_property.save()

                # Step 6: Update property status
                property_obj.status = "purchased"
                property_obj.save()

                return Response({"message": "Full payment processed"}, status=201)

            else:
                return Response({"error": "Invalid payment_type"}, status=400)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except Property.DoesNotExist:
            return Response({"error": "Property not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)






class ProductInitiatePaymentAPIView(APIView):
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            redirect_url = request.data.get("redirect_url")

            if not all([user_id, redirect_url]):
                return Response(
                    {"error": "user_id and redirect_url are required"},
                    status=400
                )

            user = User.objects.get(user_id=user_id)

            cart_items = Cart.objects.filter(user=user, product__isnull=False)

            if not cart_items.exists():
                return Response({"error": "Cart is empty"}, status=400)

            total_amount = 0

            # STEP 1: Stock validation
            for item in cart_items:
                if item.product.available_qty < item.quantity:
                    return Response(
                        {
                            "error": f"Insufficient stock for {item.product.product_name}"
                        },
                        status=400
                    )

            # STEP 2: Create Order
            order = Order.objects.create(user=user, status="pending")

            # STEP 3: Create OrderItems
            for item in cart_items:
                price = item.product.selling_price

                OrderItem.objects.create(
                    order=order,
                    product=item.product,
                    quantity=item.quantity,
                    price=price
                )

                total_amount += price * item.quantity

            order.total_amount = total_amount
            order.save(update_fields=["total_amount"])

            # STEP 4: Initiate payment
            amount_in_paise = int(total_amount * 100)

            result = initiate_payment(
                amount=amount_in_paise,
                redirect_url=redirect_url
            )

            # STEP 5: Create pending transaction
            Transaction.objects.create(
                user_id=user,
                transaction_for="product",
                order=order,
                paid_amount=total_amount,
                status="pending",
                phone_pe_merchant_order_id=result["merchant_order_id"]
            )

            return Response({
                "order_id": order.order_id,
                "merchant_order_id": result["merchant_order_id"],
                "payment_url": result["redirect_url"],
                "amount": total_amount
            }, status=200)

        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)


from django.db import transaction as db_transaction

class ProductConfirmPaymentAPIView(APIView):
    def post(self, request):
        try:
            merchant_order_id = request.data.get("merchant_order_id")

            if not merchant_order_id:
                return Response({"error": "merchant_order_id required"}, status=400)

            payment_status_data = check_payment_status(merchant_order_id)

            if payment_status_data.get("status") != "COMPLETED":
                return Response(
                    {
                        **payment_status_data,
                        "message": "Payment not completed"
                    },
                    status=202
                )

            with db_transaction.atomic():

                txn = Transaction.objects.select_for_update().get(
                    phone_pe_merchant_order_id=merchant_order_id,
                    status="pending"
                )

                order = txn.order
                user = txn.user_id

                # Deduct stock
                for item in order.items.select_related("product"):
                    product = item.product

                    if product.available_qty < item.quantity:
                        raise Exception("Stock mismatch during payment")

                    product.available_qty -= item.quantity
                    product.save(update_fields=["available_qty"])

                # Update transaction
                payment_details = payment_status_data.get("payment_details", [])

                txn.phone_pe_transaction_id = (
                    payment_details[0]["transaction_id"]
                    if payment_details else None
                )
                txn.payment_mode = (
                    payment_details[0]["payment_mode"]
                    if payment_details else None
                )
                txn.phone_pe_order_id = payment_status_data.get("order_id")
                txn.status = "success"
                txn.document_number = generate_transaction_doc_number()
                txn.save()

                # Update order
                order.status = "paid"
                order.save(update_fields=["status"])

                # Clear cart
                Cart.objects.filter(user=user).delete()

                # Invoice
                generate_product_invoice_pdf(
                    transaction=txn,
                    order=order,
                    user=user
                )

            return Response(
                {
                    "message": "Payment successful, order confirmed",
                    **payment_status_data
                },
                status=201
            )

        except Transaction.DoesNotExist:
            return Response({"error": "Transaction not found"}, status=404)
        except Exception as e:
            return Response({"error": str(e)}, status=500)





